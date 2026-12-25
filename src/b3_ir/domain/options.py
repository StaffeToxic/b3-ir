"""Options: premium trades, expiry and exercise (IN RFB 1.585/2015, arts. 57 and 60).

Quantities are counted in units of the underlying: one option of a series gives the
right to one share, and events use the same unit.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir.domain.classify import require_classified
from b3_ir.domain.models import AssetClass, Operation, Side, TradeType
from b3_ir.domain.positions import RealizedResult, build_positions
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO

# Root, month letter (A-L call, M-X put), strike digits, weekly series, European style.
_OPTION = re.compile(r"[A-Z][A-Z0-9]{3}([A-X])[0-9]{1,4}(?:W[1-5])?E?")


class OptionType(StrEnum):
    CALL = "opcao_compra"
    PUT = "opcao_venda"


class OptionEventKind(StrEnum):
    EXPIRY = "vencimento"
    EXERCISE = "exercicio"


def is_option(ticker: str) -> bool:
    return _OPTION.fullmatch(ticker) is not None


def option_type(ticker: str) -> OptionType:
    match = _OPTION.fullmatch(ticker)
    if match is None:
        raise ValueError(f"não é um código de opção: {ticker!r}")
    return OptionType.CALL if match.group(1) <= "L" else OptionType.PUT


@dataclass(frozen=True, slots=True)
class OptionEvent:
    """Expiry without exercise, or exercise, of part or all of an open position.

    The side (holder or writer) is not stated: it is the side of the open position.
    """

    date: date
    ticker: str
    kind: OptionEventKind
    quantity: Decimal
    strike: Decimal | None
    underlying: str | None
    source: str

    def __post_init__(self) -> None:
        if not is_option(self.ticker):
            raise ValueError(f"não é um código de opção: {self.ticker!r}")
        if not isinstance(self.quantity, Decimal):
            raise TypeError("quantity deve ser Decimal")
        if self.quantity <= ZERO:
            raise ValueError(f"quantidade deve ser positiva: {self.quantity}")
        if self.kind is not OptionEventKind.EXERCISE:
            return
        if self.strike is None:
            raise ValueError("exercício exige o preço de exercício")
        if not isinstance(self.strike, Decimal):
            raise TypeError("strike deve ser Decimal")
        if self.strike <= ZERO:
            raise ValueError(f"preço de exercício deve ser positivo: {self.strike}")
        if not self.underlying:
            raise ValueError("exercício exige o ativo objeto")
        if self.underlying != self.underlying.strip().upper() or is_option(self.underlying):
            raise ValueError(f"ativo objeto inválido: {self.underlying!r}")


@dataclass(frozen=True, slots=True)
class OpenOption:
    """Position still open: ``quantity`` is negative for the writer.

    ``average_premium`` is net of costs: paid plus costs for the holder, received minus
    costs for the writer.
    """

    ticker: str
    quantity: Decimal
    average_premium: Decimal


@dataclass(frozen=True, slots=True)
class OptionOutcome:
    """``exercises`` are trades of the underlying and still have to go through classify()."""

    realized: list[RealizedResult] = field(default_factory=list)
    exercises: list[Operation] = field(default_factory=list)
    open: list[OpenOption] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class _Series:
    """Running position of one series; ``premium`` and ``costs`` are totals, never negative."""

    quantity: Decimal = ZERO
    premium: Decimal = ZERO
    costs: Decimal = ZERO

    @property
    def is_long(self) -> bool:
        return self.quantity > ZERO

    def add(self, side: Side, quantity: Decimal, premium: Decimal, costs: Decimal) -> None:
        self.quantity += quantity if side is Side.BUY else -quantity
        self.premium += premium
        self.costs += costs

    def take(self, quantity: Decimal) -> tuple[Decimal, Decimal]:
        """Remove ``quantity`` at the weighted average (art. 60, § 2º).

        Taking everything returns the exact totals, so repeating decimals leave no residue.
        """
        held = abs(self.quantity)
        if quantity == held:
            premium, costs = self.premium, self.costs
        else:
            premium = self.premium * quantity / held
            costs = self.costs * quantity / held
        self.quantity -= quantity if self.is_long else -quantity
        self.premium -= premium
        self.costs -= costs
        return premium, costs


def _result(
    day: date, ticker: str, sale_value: Decimal, result: Decimal, irrf: Decimal = ZERO
) -> RealizedResult:
    return RealizedResult(day, ticker, AssetClass.OPTION, TradeType.SWING, sale_value, result, irrf)


def _trade(series: _Series, op: Operation) -> RealizedResult | None:
    """Apply a premium trade; the part against the open position realizes the result.

    Art. 60, I: "nas operações tendo por objeto a negociação da opção (prêmio), pelo
    resultado positivo apurado no encerramento de opções da mesma série". Whatever
    exceeds the open position opens the opposite side.

    Tax is withheld on the day's premiums (art. 63, II), including those that open a
    position, and is deductible from that month on (art. 63, § 8º, I and II). So an opening
    trade with IRRF yields an entry with zero result, dated when the tax was withheld.
    """
    buying = op.side is Side.BUY
    against = series.quantity != ZERO and series.is_long != buying
    closing = min(op.quantity, abs(series.quantity)) if against else ZERO
    if closing == ZERO:
        series.add(op.side, op.quantity, op.gross_value, op.costs)
        return _result(op.trade_date, op.ticker, ZERO, ZERO, op.irrf) if op.irrf else None

    closing_value = closing * op.unit_price
    closing_costs = op.costs if closing == op.quantity else op.costs * closing / op.quantity
    premium, costs = series.take(closing)
    received, paid = (premium, closing_value) if buying else (closing_value, premium)
    if closing < op.quantity:
        rest = op.quantity - closing
        series.add(op.side, rest, rest * op.unit_price, op.costs - closing_costs)
    return _result(
        op.trade_date, op.ticker, received, received - paid - costs - closing_costs, op.irrf
    )


def _describe(event: OptionEvent) -> str:
    return f"{event.kind} de {event.quantity} {event.ticker} em {event.date}"


def _require_covered(series: _Series, event: OptionEvent) -> None:
    held = abs(series.quantity)
    if held == ZERO:
        raise UnsupportedOperationError(_describe(event), "opção sem posição aberta")
    if event.quantity > held:
        raise UnsupportedOperationError(
            _describe(event), f"posição aberta de apenas {held}; nota ou evento faltando"
        )


def _expire(series: _Series, event: OptionEvent) -> RealizedResult:
    """Art. 60, § 3º: "Não havendo encerramento ou exercício da opção, o valor do prêmio
    constituirá ganho para o lançador (vendedor) e perda para o titular (comprador), na data
    do vencimento da opção."
    """
    is_long = series.is_long
    premium, costs = series.take(event.quantity)
    if is_long:
        return _result(event.date, event.ticker, ZERO, -premium - costs)
    return _result(event.date, event.ticker, premium, premium - costs)


def _exercise(series: _Series, event: OptionEvent) -> Operation:
    """Turn an exercise into a trade of the underlying that carries the premium.

    The premium is not a result of its own; art. 60 puts it in the underlying:

    - Call holder buys at the strike. II, "a": gain is "o valor da venda à vista do ativo na
      data do exercício da opção e o preço de exercício da opção, acrescido do valor do
      prêmio"; § 1º: without that sale, the cost is the strike "acrescido" of the premium.
      Either way cost = strike + premium.
    - Call writer sells at the strike. II, "b": gain is "o preço de exercício da opção,
      acrescido do valor do prêmio, e o custo de aquisição do ativo objeto". Proceeds =
      strike + premium.
    - Put holder sells at the strike. II, "c": gain is "o preço de exercício da opção e o
      valor da compra à vista do ativo, acrescido do valor do prêmio". Gain = strike -
      (purchase + premium), so the premium is a cost of the sale.
    - Put writer buys at the strike. II, "d": gain is "o preço da venda à vista do ativo na
      data do exercício da opção, acrescido do valor do prêmio, e o preço de exercício da
      opção"; § 1º: without that sale, the cost is the strike "deduzido" of the premium.
      Either way cost = strike - premium.

    Costs of the premium trades are deductible (art. 56, § 3º). Exercise has no 0,005%
    withholding (art. 63, § 3º, II, "a").
    """
    assert event.strike is not None  # guaranteed by OptionEvent
    assert event.underlying is not None
    is_long = series.is_long
    is_call = option_type(event.ticker) is OptionType.CALL
    side = Side.BUY if is_long == is_call else Side.SELL
    premium, costs = series.take(event.quantity)
    unit_price = event.strike
    if is_long:
        costs += premium
    else:
        unit_premium = premium / event.quantity
        unit_price += unit_premium if side is Side.SELL else -unit_premium
        if unit_price < ZERO:
            raise UnsupportedOperationError(
                _describe(event), "prêmio recebido maior que o preço de exercício"
            )
    return Operation(
        trade_date=event.date,
        settlement_date=event.date,
        ticker=event.underlying,
        side=side,
        quantity=event.quantity,
        unit_price=unit_price,
        costs=costs,
        irrf=ZERO,
        source=event.source,
        exercise=True,
    )


def _timeline_key(item: Operation | OptionEvent) -> tuple[date, int]:
    # Same day: trades, then exercise, then the expiry of whatever was not exercised.
    if isinstance(item, Operation):
        return item.trade_date, 0
    return item.date, 1 if item.kind is OptionEventKind.EXERCISE else 2


def _open_option(ticker: str, series: _Series) -> OpenOption:
    net = series.premium + (series.costs if series.is_long else -series.costs)
    return OpenOption(ticker, series.quantity, net / abs(series.quantity))


def settle_options(operations: Sequence[Operation], events: Sequence[OptionEvent]) -> OptionOutcome:
    """Replay classified option trades and events in date order."""
    require_classified(operations)
    for op in operations:
        if op.asset_class is not AssetClass.OPTION:
            raise ValueError(f"operação não é de opção: {op.ticker} em {op.trade_date}")

    outcome = OptionOutcome()
    # Day trade never touches the open position (art. 65, § 2º).
    day_trades = [op for op in operations if op.trade_type is TradeType.DAY]
    outcome.realized.extend(build_positions(day_trades).realized)

    timeline: list[Operation | OptionEvent] = [
        op for op in operations if op.trade_type is TradeType.SWING
    ]
    timeline.extend(events)
    timeline.sort(key=_timeline_key)
    book: dict[str, _Series] = {}
    for item in timeline:
        series = book.setdefault(item.ticker, _Series())
        if isinstance(item, Operation):
            realized = _trade(series, item)
            if realized is not None:
                outcome.realized.append(realized)
            continue
        _require_covered(series, item)
        if item.kind is OptionEventKind.EXPIRY:
            outcome.realized.append(_expire(series, item))
        else:
            outcome.exercises.append(_exercise(series, item))
    outcome.realized.sort(key=lambda r: (r.date, r.ticker, r.trade_type))

    for ticker, series in sorted(book.items()):
        if series.quantity == ZERO:
            continue
        position = _open_option(ticker, series)
        outcome.open.append(position)
        role = "titular" if series.is_long else "lançador"
        outcome.warnings.append(
            f"{ticker}: {abs(position.quantity)} opções em aberto ({role}); "
            "se a série já venceu, informe vencimento ou exercicio"
        )
    return outcome
