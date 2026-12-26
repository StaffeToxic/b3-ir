"""Investments abroad held by an individual (Lei 14.754/2023, arts. 2º to 4º, 9º and 15).

Everything is computed in reais: each purchase at the closing selling rate of its date, each
sale and each income at the one of the day it was received (IN RFB 2.180/2024, art. 57), so
the exchange variation is part of the gain (art. 9º, II). The year has one result and one
tax, due in the annual return. Points that the texts leave open are in
specs/011-foreign-investments and come out as ``UNVERIFIED``.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir import foreign_rules
from b3_ir.errors import B3IRError, UnsupportedOperationError
from b3_ir.money import ZERO, brl_text, quantize_cents
from b3_ir.rules import UNVERIFIED

Day = date  # ForeignRow has a field with the name of the type
FIRST_YEAR = 2024
FIRST_OPENING = date(FIRST_YEAR - 1, 12, 31)

# No proof of reciprocity is needed for these (P&R IRPF 2026, perguntas 136 and 142; ADs SRF
# 28/2000 and 48/2000, ADI SRF 16/2005).
RECIPROCITY = frozenset({"alemanha", "estados unidos", "reino unido"})
_COUNTRY_ALIASES = {
    "eua": "estados unidos",
    "us": "estados unidos",
    "usa": "estados unidos",
    "estados unidos da america": "estados unidos",
    "uk": "reino unido",
    "gb": "reino unido",
    "de": "alemanha",
}

OUT_OF_SCOPE = (
    "ficam fora desta conta: dinheiro parado em conta sem rendimento (em regra, a variação do "
    "dólar não paga imposto, mas a conta entra na declaração), moeda em espécie, criptoativos, "
    "empresas que você controla no exterior e trusts"
)


class ForeignKind(StrEnum):
    OPENING = "saldo_inicial"
    BUY = "compra"
    SELL = "venda"
    DIVIDEND = "dividendo"
    INTEREST = "juros"
    SPLIT = "desdobramento"
    REVERSE_SPLIT = "grupamento"
    PRIOR_LOSS = "prejuizo_anterior"


TRADES = frozenset({ForeignKind.BUY, ForeignKind.SELL})
INCOME = frozenset({ForeignKind.DIVIDEND, ForeignKind.INTEREST})
SPLITS = frozenset({ForeignKind.SPLIT, ForeignKind.REVERSE_SPLIT})
STATED = frozenset({ForeignKind.OPENING, ForeignKind.PRIOR_LOSS})
_WITH_QUANTITY = TRADES | SPLITS | {ForeignKind.OPENING}
# Purchases of a day count in the average cost of its sales.
_DAY_ORDER = {ForeignKind.SPLIT: 0, ForeignKind.REVERSE_SPLIT: 0, ForeignKind.BUY: 1}


@dataclass(frozen=True, slots=True)
class ExchangeRate:
    """Closing bulletin of the Banco Central: reais for one unit of the currency."""

    buying: Decimal
    selling: Decimal


Rates = Mapping[tuple[str, date], ExchangeRate]


@dataclass(frozen=True, slots=True)
class ForeignRow:
    """One line of the investor's file.

    ``amount`` is the whole value of the line, before foreign tax and costs, in ``currency``;
    for an opening position and a prior loss, in reais.
    """

    date: date
    kind: ForeignKind
    asset: str
    source: str
    currency: str = ""
    quantity: Decimal = ZERO
    amount: Decimal = ZERO
    costs: Decimal = ZERO
    tax: Decimal = ZERO
    country: str = ""
    credit: bool | None = None  # the investor's word on whether the foreign tax can be deducted
    received_on: Day | None = None  # settlement of a sale
    selling_rate: Decimal | None = None
    buying_rate: Decimal | None = None

    def __post_init__(self) -> None:
        kind = self.kind
        if (kind is ForeignKind.PRIOR_LOSS) == bool(self.asset):
            raise ValueError(
                f"{kind} não usa a coluna ativo" if self.asset else "informe o ativo da linha"
            )
        if kind in _WITH_QUANTITY and self.quantity <= ZERO:
            raise ValueError("a quantidade deve ser maior que zero")
        if kind is ForeignKind.OPENING:
            if self.amount < ZERO:
                raise ValueError("o custo não pode ser negativo")
        elif kind not in SPLITS and self.amount <= ZERO:
            raise ValueError("o valor deve ser maior que zero")
        if min(self.costs, self.tax) < ZERO:
            raise ValueError("custos e imposto não podem ser negativos")
        if any(rate is not None and rate <= ZERO for rate in (self.selling_rate, self.buying_rate)):
            raise ValueError("a cotação deve ser maior que zero")
        if (kind in TRADES or kind in INCOME) and (not self.currency or self.currency == "BRL"):
            raise ValueError("informe a moeda estrangeira da linha, como USD")
        if kind in STATED and self.currency not in ("", "BRL"):
            raise ValueError(f"{kind} é informado em reais; deixe a moeda vazia ou use BRL")
        if self.tax and not self.country:
            raise ValueError("informe o país do imposto pago no exterior, na coluna pais")
        if not self.tax and self.credit is not None:
            raise ValueError("a coluna abater só vale com imposto pago no exterior")
        if self.received_on and self.received_on < self.date:
            raise ValueError("a liquidação não pode ser antes da venda")

    @property
    def cash_date(self) -> Day:
        """The day the money came in: the law taxes on a cash basis."""
        return self.received_on or self.date

    @property
    def tax_is_deductible(self) -> bool:
        if self.credit is not None:
            return self.credit
        decomposed = unicodedata.normalize("NFKD", self.country.strip().lower())
        country = "".join(char for char in decomposed if not unicodedata.combining(char))
        return _COUNTRY_ALIASES.get(country, country) in RECIPROCITY


@dataclass(frozen=True, slots=True)
class ForeignEntry:
    """How one line became reais, so that the investor can check it."""

    date: date
    kind: ForeignKind
    asset: str
    currency: str
    amount: Decimal
    rate: Decimal
    amount_brl: Decimal
    cost_brl: Decimal  # of what was sold
    result_brl: Decimal  # zero for a purchase
    tax_brl: Decimal  # paid abroad, deductible or not
    source: str


@dataclass(frozen=True, slots=True)
class ForeignAsset:
    asset: str
    currency: str
    quantity: Decimal  # at 31/12
    previous_cost: Decimal
    cost: Decimal
    income: Decimal
    gain: Decimal  # negative is a loss
    result: Decimal
    foreign_tax: Decimal
    foreign_tax_credit: Decimal


@dataclass(frozen=True, slots=True)
class ForeignYear:
    year: int
    assets: tuple[ForeignAsset, ...]
    entries: tuple[ForeignEntry, ...]
    result: Decimal
    prior_loss: Decimal
    loss_used: Decimal
    base: Decimal
    rate: Decimal
    tax: Decimal
    foreign_tax: Decimal
    foreign_tax_credit: Decimal
    tax_due: Decimal
    loss_to_carry: Decimal
    warnings: tuple[str, ...]


@dataclass(slots=True)
class _Holding:
    currency: str = ""
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    opened_on: date | None = None


@dataclass(slots=True)
class _Tally:
    """What one asset did in one year, in reais."""

    income: Decimal = ZERO
    gain: Decimal = ZERO
    foreign_tax: Decimal = ZERO
    deductible_tax: Decimal = ZERO
    taxed_income: Decimal = ZERO  # what the deductible tax was paid on


@dataclass(slots=True)
class _Books:
    holdings: dict[str, _Holding] = field(default_factory=lambda: defaultdict(_Holding))
    entries: list[ForeignEntry] = field(default_factory=list)
    tallies: dict[int, dict[str, _Tally]] = field(
        default_factory=lambda: defaultdict(lambda: defaultdict(_Tally))
    )


def _cents(value: Decimal) -> Decimal:
    return quantize_cents(value, "half_up")  # rules.py, money_rounding


def _day(value: date) -> str:
    return f"{value:%d/%m/%Y}"


def _check_scope(rows: Sequence[ForeignRow], year: int) -> None:
    if year < FIRST_YEAR:
        raise UnsupportedOperationError(
            f"investimentos no exterior em {year}",
            f"as regras da Lei 14.754/2023 valem a partir de {FIRST_YEAR}",
        )
    for row in rows:
        if row.kind is ForeignKind.OPENING:
            if row.date < FIRST_OPENING or (row.date.month, row.date.day) != (12, 31):
                raise B3IRError(
                    f"{row.source}: informe o saldo inicial na data de 31/12, de 2023 em diante"
                )
            if row.date.year >= year:
                raise B3IRError(
                    f"{row.source}: com saldo inicial em {_day(row.date)}, a conta só pode ser "
                    f"feita de {row.date.year + 1} em diante"
                )
        elif row.kind is ForeignKind.PRIOR_LOSS:
            if (row.date.month, row.date.day) != (12, 31) or row.date.year < FIRST_YEAR:
                raise B3IRError(
                    f"{row.source}: informe o prejuízo na data de 31/12, de {FIRST_YEAR} em "
                    "diante; a lei não prevê usar perda de antes de 2024"
                )
            if row.date.year >= year:
                raise B3IRError(f"{row.source}: o prejuízo anterior deve ser de antes de {year}")
        elif row.date.year < FIRST_YEAR:
            raise B3IRError(
                f"{row.source}: linha de antes de {FIRST_YEAR}. Para o que você já tinha, use "
                "saldo_inicial em 31/12/2023, com o custo em reais que está na sua declaração"
            )


def _missing_rate(row: ForeignRow, day: date, column: str, rates: Rates) -> str:
    text = f"{row.source}: não há cotação do Banco Central para {row.currency} em {_day(day)}"
    known = [item for currency, item in rates if currency == row.currency]
    if not known:
        return f"{text}, porque o b3-ir não tem essa moeda; preencha a coluna {column}"
    if day > max(known):
        return f"{text}: a tabela vai até {_day(max(known))}; preencha a coluna {column}"
    earlier = max((item for item in known if item < day), default=None)
    if earlier is None:
        return f"{text}; preencha a coluna {column}"
    rate = rates[(row.currency, earlier)]
    value = f"{rate.selling if column == 'cotacao_venda' else rate.buying}".replace(".", ",")
    return (
        f"{text}. A lei não diz qual usar em dia sem cotação; preencha a coluna {column} "
        f"(a última antes desse dia é {value}, de {_day(earlier)})"
    )


@dataclass(slots=True)
class _Converter:
    """Finds the rate of each line and gathers every missing one, to refuse them at once."""

    rates: Rates
    missing: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)

    def _rate(self, row: ForeignRow, day: date, typed: Decimal | None, column: str) -> Decimal:
        official = self.rates.get((row.currency, day))
        selling = column == "cotacao_venda"
        value = (official.selling if selling else official.buying) if official else None
        if typed is not None:
            if value is not None and value != typed:
                self.changed.append(row.source)
            return typed
        if value is None:
            self.missing.append(_missing_rate(row, day, column, self.rates))
            return ZERO
        return value

    def selling(self, row: ForeignRow) -> Decimal:
        return self._rate(row, row.cash_date, row.selling_rate, "cotacao_venda")

    def buying(self, row: ForeignRow) -> Decimal:
        return self._rate(row, row.cash_date, row.buying_rate, "cotacao_compra")


def _move(holding: _Holding, row: ForeignRow, value: Decimal) -> Decimal:
    """Apply the row to the position; returns the cost in reais of what was sold."""
    if holding.opened_on and row.date <= holding.opened_on:
        raise B3IRError(
            f"{row.source}: {row.asset} tem saldo inicial em {_day(holding.opened_on)}, que já "
            "inclui o que houve até esse dia; retire a linha"
        )
    match row.kind:
        case ForeignKind.OPENING:
            if holding.quantity:
                raise B3IRError(
                    f"{row.source}: {row.asset} já tem compras antes do saldo inicial; deixe só um"
                )
            holding.quantity, holding.cost = row.quantity, row.amount
            holding.opened_on = row.date
        case ForeignKind.BUY:
            holding.quantity += row.quantity
            holding.cost += value
        case ForeignKind.SPLIT | ForeignKind.REVERSE_SPLIT:
            change = row.quantity if row.kind is ForeignKind.SPLIT else -row.quantity
            if not holding.quantity or holding.quantity + change <= ZERO:
                raise B3IRError(f"{row.source}: {row.kind} maior que a posição em {row.asset}")
            holding.quantity += change
        case _:
            if row.quantity > holding.quantity:
                raise B3IRError(
                    f"{row.source}: venda de {row.quantity.normalize():f} {row.asset}, mas só há "
                    f"{holding.quantity.normalize():f}. Falta uma compra ou o saldo_inicial; venda "
                    "a descoberto não é calculada"
                )
            whole = row.quantity == holding.quantity
            sold = holding.cost if whole else holding.cost * row.quantity / holding.quantity
            holding.quantity -= row.quantity
            holding.cost -= sold
            return sold
    return ZERO


def _record(books: _Books, row: ForeignRow, year: int, convert: _Converter) -> None:
    holding = books.holdings[row.asset]
    if row.currency not in ("", "BRL"):
        if holding.currency not in ("", row.currency):
            raise B3IRError(
                f"{row.source}: {row.asset} aparece em {holding.currency} e em {row.currency}; use "
                "nomes diferentes para cada um"
            )
        holding.currency = row.currency
    received = row.cash_date.year <= year
    has_rate = (row.kind in TRADES or row.kind in INCOME) and received
    rate = convert.selling(row) if has_rate else ZERO
    value = row.amount * rate
    cost = ZERO if row.kind in INCOME else _move(holding, row, value)
    if not has_rate:
        return
    tax = row.tax * convert.buying(row) if row.tax else ZERO
    result = ZERO if row.kind is ForeignKind.BUY else value - cost
    tally = books.tallies[row.cash_date.year][row.asset]
    if row.kind in INCOME:
        tally.income += result
    else:
        tally.gain += result
    tally.foreign_tax += tax
    if row.tax_is_deductible and tax:
        tally.deductible_tax += tax
        tally.taxed_income += result
    books.entries.append(
        ForeignEntry(
            date=row.cash_date,
            kind=row.kind,
            asset=row.asset,
            currency=row.currency,
            amount=row.amount,
            rate=rate,
            amount_brl=value,
            cost_brl=cost,
            result_brl=result,
            tax_brl=tax,
            source=row.source,
        )
    )


def _credit(tally: _Tally, result: Decimal, base: Decimal) -> tuple[Decimal, Decimal]:
    """(what is deducted, what a wider reading of the limit would allow).

    The limit is the tax with the income minus the tax without it (art. 4º, § 1º). ``base`` is
    the year's result after prior losses. The narrow reading takes only the income the foreign
    tax was paid on, and never more than the result of the asset.
    """
    rate = foreign_rules.rate()

    def limit(income: Decimal) -> Decimal:
        included, left_out = max(base, ZERO), max(base - max(income, ZERO), ZERO)
        return _cents(rate * (included - left_out))

    paid = _cents(tally.deductible_tax)
    narrow = min(paid, limit(min(tally.taxed_income, result)))
    return narrow, min(paid, limit(max(tally.taxed_income, result)))


def _opening_loss(rows: Iterable[ForeignRow], books: _Books) -> Decimal:
    stated = [row for row in rows if row.kind is ForeignKind.PRIOR_LOSS]
    if not stated:
        return ZERO
    if len(stated) > 1:
        raise B3IRError("informe só um prejuizo_anterior: o total que sobrou no fim do ano")
    row = stated[0]
    if any(item.kind is not ForeignKind.BUY and item.date <= row.date for item in books.entries):
        raise B3IRError(
            f"{row.source}: o arquivo também tem vendas ou rendimentos até {_day(row.date)}, que o "
            "prejuízo informado já inclui; deixe só um dos dois"
        )
    return _cents(row.amount)


def _row_warnings(
    rows: Sequence[ForeignRow], year: int, today: date, changed: Sequence[str]
) -> list[str]:
    warnings: list[str] = []
    if year >= today.year:
        warnings.append(f"{year} ainda não acabou: a conta vai só até o que está no arquivo")
    if changed:
        warnings.append(
            f"usei a cotação do seu arquivo no lugar da do Banco Central em: {', '.join(changed)}"
        )
    in_year = [row for row in rows if row.cash_date.year == year]
    undated = [r for r in in_year if r.kind is ForeignKind.SELL and r.received_on is None]
    if undated:
        warnings.append(
            f"{len(undated)} venda(s) sem a coluna liquidacao: usei o câmbio do dia da venda. O "
            "que vale é o dia em que o dinheiro entrou (IN RFB 2.180/2024, art. 10, par. único)"
        )
    pending = [
        row
        for row in rows
        if row.kind is ForeignKind.SELL and row.date.year <= year < row.cash_date.year
    ]
    warnings.extend(
        f"{row.asset}: venda de {_day(row.date)} recebida em {_day(row.cash_date)}; o resultado "
        f"fica para {row.cash_date.year}"
        for row in pending
    )
    if any(row.costs for row in rows):
        warnings.append(
            f"{UNVERIFIED}: corretagem e taxas não foram somadas ao custo nem descontadas do "
            "ganho, porque a lei diz que não há dedução da base; o imposto pode ser um pouco menor"
        )
    if any(row.kind is ForeignKind.OPENING and row.date == FIRST_OPENING for row in rows):
        warnings.append(
            f"{UNVERIFIED}: para o que você tinha antes de 2024, usei como custo o valor em reais "
            "que você informou; ele deve ser o da declaração de 31/12/2023, com a atualização de "
            "8% (Abex), se você pagou"
        )
    refused = sorted(
        {r.country for r in in_year if r.tax and r.credit is None and not r.tax_is_deductible}
    )
    if refused:
        warnings.append(
            f"imposto pago em {', '.join(refused)} não foi abatido. Só abate com acordo do país "
            "com o Brasil ou reciprocidade, e se você não puder pedir o imposto de volta lá. Se "
            "for o caso, escreva sim na coluna abater"
        )
    return warnings


def foreign_year(rows: Sequence[ForeignRow], rates: Rates, year: int, today: date) -> ForeignYear:
    """The year's result, tax and position in reais. ``rows`` may cover several years."""
    _check_scope(rows, year)
    rows = [row for row in rows if row.date.year <= year]
    ordered = sorted(rows, key=lambda row: (row.date, _DAY_ORDER.get(row.kind, 2)))
    books, convert = _Books(), _Converter(rates)
    trades = [row for row in ordered if row.kind is not ForeignKind.PRIOR_LOSS]
    for row in trades:
        if row.date.year < year:
            _record(books, row, year, convert)
    previous_costs = {name: held.cost for name, held in books.holdings.items()}
    for row in trades:
        if row.date.year == year:
            _record(books, row, year, convert)
    if convert.missing:
        raise B3IRError("; ".join(convert.missing))

    prior = _opening_loss(rows, books)
    for past in range(FIRST_YEAR, year):
        total = sum((_result(tally) for tally in books.tallies[past].values()), ZERO)
        prior = max(prior - total, ZERO)

    tallies = books.tallies[year]
    result = sum((_result(tally) for tally in tallies.values()), ZERO)
    net = result - prior
    base = max(net, ZERO)
    tax = _cents(base * foreign_rules.rate())
    assets: list[ForeignAsset] = []
    wider = ZERO
    for name in sorted(books.holdings):
        held, tally = books.holdings[name], tallies[name]
        credit, wide = _credit(tally, _result(tally), net)
        wider += wide
        item = ForeignAsset(
            asset=name,
            currency=held.currency,
            quantity=held.quantity,
            previous_cost=_cents(previous_costs.get(name, ZERO)),
            cost=_cents(held.cost),
            income=_cents(tally.income),
            gain=_result(tally) - _cents(tally.income),
            result=_result(tally),
            foreign_tax=_cents(tally.foreign_tax),
            foreign_tax_credit=credit,
        )
        if item.quantity or item.previous_cost or item.income or item.gain or item.foreign_tax:
            assets.append(item)
    credits = sum((item.foreign_tax_credit for item in assets), ZERO)
    credit = min(credits, tax)
    foreign_tax = sum((item.foreign_tax for item in assets), ZERO)
    deductible = sum((_cents(tally.deductible_tax) for tally in tallies.values()), ZERO)
    warnings = _row_warnings(rows, year, today, convert.changed)
    if credits != credit or min(wider, tax) != credit:
        warnings.append(
            f"{UNVERIFIED}: a lei não detalha o limite do imposto pago no exterior quando há "
            f"perdas ou outros ganhos; usei a conta mais prudente. O abatimento pode chegar a "
            f"R$ {brl_text(min(wider, tax))}"
        )
    if deductible > credit:
        warnings.append(
            f"R$ {brl_text(deductible - credit)} de imposto pago no exterior passaram do limite e "
            "não abatem nada, nem em outro ano (Lei 14.754/2023, art. 4º, §§ 1º e 4º)"
        )
    if credit:
        warnings.append(
            "o abatimento só vale para imposto que você não pode pedir de volta no exterior, e com "
            "comprovante (Lei 14.754/2023, art. 4º, § 3º); se puder, escreva nao na coluna abater"
        )
    return ForeignYear(
        year=year,
        assets=tuple(assets),
        entries=tuple(item for item in books.entries if item.date.year == year),
        result=result,
        prior_loss=prior,
        loss_used=min(prior, max(result, ZERO)),
        base=base,
        rate=foreign_rules.rate(),
        tax=tax,
        foreign_tax=foreign_tax,
        foreign_tax_credit=credit,
        tax_due=tax - credit,
        loss_to_carry=max(-net, ZERO),
        warnings=tuple(warnings),
    )


def _result(tally: _Tally) -> Decimal:
    """In cents, as typed in the return for each asset; the year adds these up."""
    return _cents(tally.income + tally.gain)
