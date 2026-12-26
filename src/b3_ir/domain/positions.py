"""Average price engine and realized results (FR-007, research R3)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from b3_ir.domain.classify import require_classified, right_of
from b3_ir.domain.models import (
    AssetClass,
    CapitalReturn,
    CorporateEvent,
    EventKind,
    OpeningPosition,
    Operation,
    Position,
    PositionEvent,
    Side,
    TickerChange,
    TradeType,
)
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO, brl_text
from b3_ir.rules import UNVERIFIED

# Subscription periods last weeks. Past this, the same code means another offer.
RIGHT_LIFE = timedelta(days=90)


@dataclass(frozen=True, slots=True)
class RealizedResult:
    """Net result of a swing sale or of one day's day-trade on a ticker."""

    date: date
    ticker: str
    asset_class: AssetClass
    trade_type: TradeType
    sale_value: Decimal  # gross sale value, used for the stock exemption test
    result: Decimal  # sale value - sale costs - cost basis
    irrf: Decimal
    exercise: bool = False  # shares delivered in an option exercise
    unknown_cost: bool = False  # ``result`` and ``irrf`` are left at zero, not computed


@dataclass
class PositionLedger:
    positions: dict[str, Position] = field(default_factory=dict)
    realized: list[RealizedResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rights_bought: dict[str, date] = field(default_factory=dict)  # last purchase

    def open_positions(self) -> list[Position]:
        return sorted(
            (p for p in self.positions.values() if p.quantity > ZERO), key=lambda p: p.ticker
        )


def _event_rank(item: Operation | PositionEvent) -> int:
    """Order of items on the same day; items of equal rank keep the input order.

    1. splits, reverse splits and bonuses; 2. capital returns; 3. ticker changes, so
    trades of that day already find the new ticker; 4. buys; 5. subscriptions, which use
    the rights bought until then; 6. sells; 7. opening positions, which are the state at
    the end of the day.
    """
    match item:
        case CorporateEvent():
            return 5 if item.kind is EventKind.SUBSCRIPTION else 1
        case CapitalReturn():
            return 2
        case TickerChange():
            return 3
        case Operation():
            return 4 if item.side is Side.BUY else 6
        case OpeningPosition():
            return 7


def _held(ledger: PositionLedger, ticker: str, label: str) -> Position:
    current = ledger.positions.get(ticker)
    if current is None or current.quantity == ZERO:
        raise UnsupportedOperationError(label, "evento sem posição aberta")
    return current


def _apply_opening(ledger: PositionLedger, opening: OpeningPosition) -> None:
    if opening.asset_class is None:
        raise ValueError(f"saldo inicial não classificado: {opening.ticker}")
    ledger.positions[opening.ticker] = Position(
        opening.ticker,
        opening.asset_class,
        opening.quantity,
        opening.quantity * opening.unit_cost,
    )


def _apply_ticker_change(ledger: PositionLedger, change: TickerChange) -> None:
    """Move the whole cost to the new ticker (IN RFB 1.585/2015, art. 58, § 6º)."""
    if change.new_asset_class is None:
        raise ValueError(f"troca de ticker não classificada: {change.new_ticker}")
    label = f"troca de {change.ticker} por {change.new_ticker} em {change.date}"
    old = _held(ledger, change.ticker, label)
    new = ledger.positions.get(change.new_ticker)
    ledger.positions[change.ticker] = Position(change.ticker, old.asset_class, ZERO, ZERO)
    ledger.positions[change.new_ticker] = Position(
        change.new_ticker,
        change.new_asset_class,
        (new.quantity if new else ZERO) + change.quantity,
        (new.total_cost if new else ZERO) + old.total_cost,
    )


def _apply_capital_return(ledger: PositionLedger, event: CapitalReturn) -> None:
    """Reduce the cost by the cash received (IN RFB 1.585/2015, art. 58, § 8º)."""
    label = f"restituição de capital de {event.ticker} em {event.date}"
    current = _held(ledger, event.ticker, label)
    if current.asset_class is not AssetClass.STOCK:
        raise UnsupportedOperationError(
            label, "a regra confirmada (IN RFB 1.585/2015, art. 58, § 8º) só trata de ações"
        )
    if event.amount > current.total_cost:
        raise UnsupportedOperationError(
            label,
            f"valor de R$ {brl_text(event.amount)} maior que o custo de "
            f"R$ {brl_text(current.total_cost)}; tratamento do excesso não confirmado",
        )
    ledger.positions[event.ticker] = Position(
        event.ticker, current.asset_class, current.quantity, current.total_cost - event.amount
    )


def _exercise_rights(ledger: PositionLedger, event: CorporateEvent) -> Decimal:
    """Take the exercised rights out of their position and return what they cost.

    The price paid for the right is part of the acquisition cost of the asset (IN RFB
    1.585/2015, art. 58), as art. 60, § 1º says of the premium of an exercised option.
    """
    right = right_of(event.ticker)
    if right is None:
        return ZERO
    _expire_rights(ledger, right, event.date)
    held = ledger.positions.get(right)
    if held is None or held.asset_class is not AssetClass.RIGHT or held.quantity == ZERO:
        return ZERO
    used = min(event.quantity_delta, held.quantity)
    cost = held.total_cost if used == held.quantity else held.average_price * used
    ledger.positions[held.ticker] = Position(
        held.ticker, held.asset_class, held.quantity - used, held.total_cost - cost
    )
    if cost > ZERO:
        ledger.warnings.append(
            f"{UNVERIFIED}: subscrição de {event.ticker} em {event.date:%d/%m/%Y}: "
            f"R$ {brl_text(cost)} pagos por {used.normalize():f} direito(s) {held.ticker} foram "
            "somados ao custo; não há texto da Receita sobre este caso. Se você também recebeu "
            "direitos de graça e não exerceu todos, lance os recebidos no CSV como compra a preço "
            "0, para o custo médio sair certo"
        )
    if event.ticker not in ledger.positions and event.asset_class and used == event.quantity_delta:
        # Rights bought by someone who did not have the asset.
        ledger.positions[event.ticker] = Position(event.ticker, event.asset_class, ZERO, ZERO)
    return cost


def _apply_corporate_event(ledger: PositionLedger, event: CorporateEvent) -> None:
    if event.kind is EventKind.SUBSCRIPTION:
        _apply_subscription(ledger, event)
        return
    current = _held(ledger, event.ticker, f"{event.kind} {event.ticker} em {event.date}")
    quantity = current.quantity + event.quantity_delta
    if quantity <= ZERO:
        raise UnsupportedOperationError(
            f"{event.kind} {event.ticker} em {event.date}", "evento zeraria a posição"
        )
    total_cost = current.total_cost
    if event.unit_cost is not None:  # bonus
        total_cost += event.quantity_delta * event.unit_cost
    ledger.positions[event.ticker] = Position(
        event.ticker, current.asset_class, quantity, total_cost
    )


def _apply_subscription(ledger: PositionLedger, event: CorporateEvent) -> None:
    assert event.unit_cost is not None  # guaranteed by CorporateEvent
    rights_cost = _exercise_rights(ledger, event)
    # A position sold out before the exercise is fine: the cost of the new shares is known.
    current = ledger.positions.get(event.ticker)
    if current is None:
        raise UnsupportedOperationError(
            f"{event.kind} {event.ticker} em {event.date}", "evento sem posição aberta"
        )
    ledger.positions[event.ticker] = Position(
        event.ticker,
        current.asset_class,
        current.quantity + event.quantity_delta,
        current.total_cost + event.quantity_delta * event.unit_cost + rights_cost,
    )


def _received_rights(ledger: PositionLedger, op: Operation, current: Position) -> Position:
    """Rights sold without a purchase came with the shares, for free.

    The cost is zero (IN RFB 1.585/2015, art. 58, § 7º, III), which never understates the
    tax. Whether the market value could be used instead (§ 3º, IV) was not confirmed.
    """
    received = op.quantity - current.quantity
    text = (
        f"{op.ticker}: {received.normalize():f} direito(s) vendido(s) em {op.trade_date:%d/%m/%Y} "
        "sem compra foram tratados como recebidos de graça, com custo zero. Se você os comprou, "
        "informe a compra"
    )
    if current.quantity > ZERO:
        text += (
            ". Como você também comprou direitos, confira o custo médio: para somar os recebidos, "
            "lance-os no CSV como compra a preço 0 na data em que chegaram"
        )
    ledger.warnings.append(text)
    return Position(op.ticker, AssetClass.RIGHT, op.quantity, current.total_cost)


def _drop_right(ledger: PositionLedger, ticker: str) -> None:
    held = ledger.positions.pop(ticker)
    if held.total_cost > ZERO:
        ledger.warnings.append(
            f"{ticker}: {held.quantity.normalize():f} direito(s) comprado(s) por "
            f"R$ {brl_text(held.total_cost)} e não vendido(s) nem exercido(s) ficaram fora da "
            "carteira. Se você os exerceu, informe a subscrição (tipo subscricao no CSV); se "
            "venceram, a perda não foi calculada"
        )


def _expire_rights(ledger: PositionLedger, ticker: str, day: date) -> None:
    """The code of a right is used again in the next offer; an old cost must not go with it."""
    bought = ledger.rights_bought.get(ticker)
    if ticker in ledger.positions and bought is not None and day - bought > RIGHT_LIFE:
        _drop_right(ledger, ticker)


def _drop_unsold_rights(ledger: PositionLedger) -> None:
    """Rights last a few weeks: what was neither sold nor exercised has expired."""
    for ticker, held in list(ledger.positions.items()):
        if held.asset_class is AssetClass.RIGHT:
            _drop_right(ledger, ticker)


def _apply_swing(ledger: PositionLedger, op: Operation) -> None:
    assert op.asset_class is not None
    if op.asset_class is AssetClass.RIGHT:
        _expire_rights(ledger, op.ticker, op.trade_date)
        if op.side is Side.BUY:
            ledger.rights_bought[op.ticker] = op.trade_date
    current = ledger.positions.get(op.ticker) or Position(op.ticker, op.asset_class, ZERO, ZERO)
    if op.side is Side.BUY:
        ledger.positions[op.ticker] = Position(
            op.ticker,
            op.asset_class,
            current.quantity + op.quantity,
            current.total_cost + op.gross_value + op.costs,
        )
        return
    if op.asset_class is AssetClass.RIGHT and op.quantity > current.quantity:
        current = _received_rights(ledger, op, current)
    if op.quantity > current.quantity:
        raise UnsupportedOperationError(
            f"venda de {op.quantity} {op.ticker} em {op.trade_date}",
            f"posição de apenas {current.quantity}; venda a descoberto ou nota faltando",
        )
    remaining = current.quantity - op.quantity
    # Selling keeps the average price. Selling everything takes the whole cost, so
    # repeating decimals in the average price never leave a residue.
    if remaining > ZERO:
        cost_basis = current.average_price * op.quantity
        remaining_cost = current.total_cost - cost_basis
    else:
        cost_basis = current.total_cost
        remaining_cost = ZERO
    ledger.positions[op.ticker] = Position(op.ticker, op.asset_class, remaining, remaining_cost)
    ledger.realized.append(
        RealizedResult(
            op.trade_date,
            op.ticker,
            op.asset_class,
            TradeType.SWING,
            op.gross_value,
            op.gross_value - op.costs - cost_basis,
            op.irrf,
            op.exercise,
        )
    )


def _day_trade_results(operations: Sequence[Operation]) -> list[RealizedResult]:
    groups: dict[tuple[date, str, str], list[Operation]] = defaultdict(list)
    for op in operations:
        if op.trade_type is TradeType.DAY:
            groups[(op.trade_date, op.ticker, op.broker or "")].append(op)
    results: list[RealizedResult] = []
    for (day, ticker, _broker), ops in sorted(groups.items()):
        sells = [op for op in ops if op.side is Side.SELL]
        buys = [op for op in ops if op.side is Side.BUY]
        sale_value = sum((op.gross_value for op in sells), ZERO)
        proceeds = sale_value - sum((op.costs for op in sells), ZERO)
        cost = sum((op.gross_value + op.costs for op in buys), ZERO)
        asset_class = ops[0].asset_class
        assert asset_class is not None
        results.append(
            RealizedResult(
                day,
                ticker,
                asset_class,
                TradeType.DAY,
                sale_value,
                proceeds - cost,
                sum((op.irrf for op in ops), ZERO),
            )
        )
    return results


def _check_openings(operations: Sequence[Operation], events: Sequence[PositionEvent]) -> None:
    """Refuse an opening position whose cost would be counted twice."""
    openings: dict[str, OpeningPosition] = {}
    activity = [(op.ticker, op.trade_date) for op in operations]
    for event in events:
        if isinstance(event, OpeningPosition):
            if event.ticker in openings:
                raise UnsupportedOperationError(
                    f"saldo inicial de {event.ticker} em {event.date}",
                    f"já existe outro saldo inicial em {openings[event.ticker].date}",
                )
            openings[event.ticker] = event
            continue
        activity.append((event.ticker, event.date))
        if isinstance(event, TickerChange):
            activity.append((event.new_ticker, event.date))
    for ticker, day in activity:
        opening = openings.get(ticker)
        if opening is not None and day <= opening.date:
            raise UnsupportedOperationError(
                f"saldo inicial de {ticker} em {opening.date}",
                f"há operação ou evento de {ticker} em {day}, até a data do saldo: o custo "
                "seria contado duas vezes; mantenha só um dos dois",
            )


def build_positions(
    operations: Sequence[Operation],
    events: Iterable[PositionEvent] = (),
    until: date | None = None,
) -> PositionLedger:
    """Replay classified operations and events in date order (same day: _event_rank)."""
    require_classified(operations)
    events = list(events)
    _check_openings(operations, events)
    in_range_ops = [op for op in operations if until is None or op.trade_date <= until]
    timeline: list[Operation | PositionEvent] = [
        op for op in in_range_ops if op.trade_type is TradeType.SWING
    ]
    timeline.extend(ev for ev in events if until is None or ev.date <= until)
    timeline.sort(
        key=lambda item: (
            item.trade_date if isinstance(item, Operation) else item.date,
            _event_rank(item),
        )
    )

    ledger = PositionLedger()
    for item in timeline:
        match item:
            case Operation():
                _apply_swing(ledger, item)
            case CorporateEvent():
                _apply_corporate_event(ledger, item)
            case OpeningPosition():
                _apply_opening(ledger, item)
            case TickerChange():
                _apply_ticker_change(ledger, item)
            case CapitalReturn():
                _apply_capital_return(ledger, item)
    _drop_unsold_rights(ledger)
    ledger.realized.extend(_day_trade_results(in_range_ops))
    ledger.realized.sort(key=lambda r: (r.date, r.ticker, r.trade_type))
    return ledger
