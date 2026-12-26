"""Monthly tax on crypto assets held in Brazil (specs/012-crypto-assets).

Each sale is taxed on its own: a loss never reduces the gain of another sale (IN SRF
84/2001, art. 2º, sole paragraph). Crypto abroad follows Lei 14.754/2023 and is set apart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise

from b3_ir import rules
from b3_ir.domain.assessment import due_date
from b3_ir.domain.crypto_rules import (
    FIRST_YEAR,
    LAST_CHECKED_YEAR,
    RETURN_CODES,
    RETURN_GROUP,
    crypto_amount,
    crypto_rule,
)
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO, brl_text, quantize_cents


def quantity_text(value: Decimal) -> str:
    """Every digit, with a decimal comma: 0.50 is "0,5"."""
    return f"{value.normalize():f}".replace(".", ",")


class CryptoKind(StrEnum):
    BUY = "compra"
    SELL = "venda"
    SWAP = "troca"
    OPENING = "saldo_inicial"


class CryptoPlace(StrEnum):
    BRAZIL = "brasil"
    OWN_WALLET = "propria"  # no intermediary; in Brazil for who lives in Brazil
    ABROAD = "exterior"


@dataclass(frozen=True, slots=True)
class CryptoRow:
    """One row of the file. ``value`` is the total in reais, before the fees."""

    date: date
    kind: CryptoKind
    asset: str
    quantity: Decimal
    value: Decimal
    fees: Decimal
    place: CryptoPlace
    source: str
    new_asset: str = ""
    new_quantity: Decimal = ZERO

    def __post_init__(self) -> None:
        if not self.asset:
            raise ValueError("falta o nome do criptoativo na coluna ativo")
        if self.quantity <= ZERO:
            raise ValueError("a quantidade deve ser maior que zero")
        if self.fees < ZERO:
            raise ValueError("as taxas não podem ser negativas")
        opening = self.kind is CryptoKind.OPENING
        if self.value < ZERO or (self.value == ZERO and not opening):
            raise ValueError("o valor em reais deve ser maior que zero")
        if self.is_sale and self.fees > self.value:
            raise ValueError("as taxas são maiores que o valor da venda")
        if self.kind is CryptoKind.SWAP:
            if not self.new_asset or self.new_quantity <= ZERO:
                raise ValueError("troca precisa das colunas novo_ativo e nova_quantidade")
            if self.new_asset == self.asset:
                raise ValueError("troca de um criptoativo por ele mesmo")
        elif self.new_asset or self.new_quantity != ZERO:
            raise ValueError(f"{self.kind} não usa novo_ativo nem nova_quantidade")

    @property
    def is_sale(self) -> bool:
        return self.kind in (CryptoKind.SELL, CryptoKind.SWAP)


@dataclass(frozen=True, slots=True)
class CryptoSale:
    date: date
    asset: str
    quantity: Decimal
    value: Decimal  # before fees: what counts for the exemption
    fees: Decimal
    cost: Decimal
    gain: Decimal  # negative for a loss
    swapped_for: str
    cost_unverified: bool  # another way of computing the cost could give another gain


@dataclass(frozen=True, slots=True)
class CryptoDarf:
    code: str
    period: str
    due_date: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class CryptoMonth:
    month: str
    sales: tuple[CryptoSale, ...]
    sales_total: Decimal
    sales_abroad: Decimal
    gains: Decimal
    losses: Decimal  # positive number; never offset
    exempt: Decimal
    taxable: Decimal
    tax: Decimal
    carryover: Decimal  # tax below the minimum of the DARF, left for the next months
    darf: CryptoDarf | None
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CryptoHolding:
    asset: str
    quantity: Decimal
    total_cost: Decimal
    group: str
    code: str | None  # None when the official list does not name the asset
    in_return: bool


@dataclass(frozen=True, slots=True)
class CryptoYear:
    year: int
    finished: bool
    months: tuple[CryptoMonth, ...]
    holdings: tuple[CryptoHolding, ...]
    set_apart: tuple[str, ...]  # rows abroad, not computed
    warnings: tuple[str, ...]

    @property
    def incomplete(self) -> bool:
        return bool(self.set_apart)

    @property
    def unverified(self) -> bool:
        return any(w.startswith(rules.UNVERIFIED) for m in self.months for w in m.warnings)


@dataclass(slots=True)
class _Balance:
    quantity: Decimal = ZERO
    cost: Decimal = ZERO
    mixed: bool = False  # made of purchases at different unit costs
    split: bool = False  # part of a mixed balance was already sold


@dataclass
class _Book:
    balances: dict[str, _Balance] = field(default_factory=dict)
    last_row: dict[str, date] = field(default_factory=dict)
    openings: dict[str, date] = field(default_factory=dict)

    def touch(self, asset: str, day: date) -> _Balance:
        opened = self.openings.get(asset)
        if opened is not None and day <= opened:
            raise UnsupportedOperationError(
                f"{asset} em {day:%d/%m/%Y}",
                "o saldo inicial vale para o fim do dia dele; tire do arquivo as operações "
                "até essa data",
            )
        self.last_row[asset] = day
        return self.balances.setdefault(asset, _Balance())

    def open(self, row: CryptoRow) -> None:
        if row.asset in self.last_row or row.asset in self.openings:
            raise UnsupportedOperationError(
                f"saldo inicial de {row.asset} em {row.date:%d/%m/%Y}",
                "já há operações ou saldo dele antes; mantenha só um dos dois",
            )
        self.openings[row.asset] = row.date
        self.balances[row.asset] = _Balance(row.quantity, row.value, mixed=True)

    def add(self, asset: str, day: date, quantity: Decimal, cost: Decimal) -> None:
        held = self.touch(asset, day)
        if held.quantity > ZERO and held.cost * quantity != cost * held.quantity:
            held.mixed = True
        held.quantity += quantity
        held.cost += cost

    def remove(self, row: CryptoRow) -> CryptoSale:
        held = self.touch(row.asset, row.date)
        if row.quantity > held.quantity:
            raise UnsupportedOperationError(
                f"{row.kind} de {row.asset} em {row.date:%d/%m/%Y} ({row.source})",
                f"o saldo no Brasil é {quantity_text(held.quantity)} e saíram "
                f"{quantity_text(row.quantity)}; falta uma compra ou um saldo_inicial. "
                "Criptoativo que veio do exterior ainda não é calculado",
            )
        everything = row.quantity == held.quantity
        doubtful = held.split or (held.mixed and not everything)
        if everything:
            cost = held.cost
            self.balances[row.asset] = _Balance()
        else:
            cost = held.cost * row.quantity / held.quantity
            held.quantity -= row.quantity
            held.cost -= cost
            held.split = doubtful
        return CryptoSale(
            date=row.date,
            asset=row.asset,
            quantity=row.quantity,
            value=row.value,
            fees=row.fees,
            cost=cost,
            gain=row.value - row.fees - cost,
            swapped_for=row.new_asset,
            cost_unverified=doubtful,
        )


def _run(rows: Sequence[CryptoRow], end: date) -> tuple[_Book, list[CryptoSale]]:
    """Balances and sales in Brazil until ``end``."""
    book = _Book()
    sales: list[CryptoSale] = []
    for row in rows:
        if row.place is CryptoPlace.ABROAD or row.date > end:
            continue
        if row.kind is CryptoKind.OPENING:
            book.open(row)
        elif row.kind is CryptoKind.BUY:
            book.add(row.asset, row.date, row.quantity, row.value + row.fees)
        else:
            sales.append(book.remove(row))
            if row.kind is CryptoKind.SWAP:
                # The fee already reduced the sale; the cost is the market value received.
                book.add(row.new_asset, row.date, row.new_quantity, row.value)
    return book, sales


def _check_order(rows: Sequence[CryptoRow]) -> None:
    for before, after in pairwise(rows):
        if after.date < before.date:
            raise UnsupportedOperationError(
                after.source,
                "as linhas devem ir da data mais antiga para a mais nova, porque a ordem muda "
                "o custo médio; ordene o arquivo",
            )


def _check_band(sales: Sequence[CryptoSale], year: int) -> None:
    """Refuse gains over the first band (Lei 8.981/1995, art. 21, § 3º).

    Sales in parts add up until the end of the next year, but no text says whether units of a
    crypto are parts of one asset. Up to the limit, both readings give the same rate.
    """
    gains = sum((s.gain for s in sales if s.gain > ZERO and s.date.year >= year - 1), ZERO)
    limit = crypto_amount("crypto_first_band_limit", date(year, 1, 1))
    if gains > limit:
        raise UnsupportedOperationError(
            f"ganhos de R$ {brl_text(gains)} em {year - 1} e {year}",
            f"acima de R$ {brl_text(limit)} a alíquota sobe até 22,5%, e a regra para somar as "
            "vendas não está clara; procure um contador",
        )


def _month(
    year: int,
    month: int,
    sales: Sequence[CryptoSale],
    abroad: Decimal,
    carried: dict[str, Decimal],
) -> CryptoMonth:
    """Assess one month; ``carried`` has the tax below the minimum, by DARF code."""
    start = date(year, month, 1)
    limit = crypto_amount("crypto_sale_exemption_limit", start)
    total = sum((s.value for s in sales), ZERO)
    gains = sum((s.gain for s in sales if s.gain > ZERO), ZERO)
    losses = -sum((s.gain for s in sales if s.gain < ZERO), ZERO)
    doubtful: list[str] = []
    warnings: list[str] = []

    if any(s.cost_unverified for s in sales):
        doubtful.append(
            "custo médio (a norma só fala dele para ações; aqui foi usado por analogia)"
        )
    exempt = gains if total + abroad <= limit else ZERO
    taxable = gains - exempt
    if taxable > ZERO and total <= limit:
        doubtful.append(
            f"isenção: as vendas no Brasil somam R$ {brl_text(total)}, mas passam de "
            f"R$ {brl_text(limit)} com as do exterior. A Receita dá duas respostas "
            "(perguntas 653 e 679 do IRPF 2026); aqui o ganho foi tributado"
        )
    if losses > ZERO:
        warnings.append(
            f"prejuízo de R$ {brl_text(losses)}: não pode ser descontado de nenhum ganho "
            "(IN SRF 84/2001, art. 2º, parágrafo único)"
        )

    tax = taxable * crypto_amount("crypto_gain_rate", start)
    code_rule = crypto_rule("crypto_darf_code", start)
    code = str(code_rule.value)
    # Only tax of the same code adds up (Lei 9.430/1996, art. 68, § 1º).
    for other in [c for c, amount in carried.items() if c != code and amount > ZERO]:
        warnings.append(
            f"R$ {brl_text(carried.pop(other))} de imposto abaixo do mínimo ficaram no código "
            f"{other} e não se somam ao código {code}; junte a outro imposto do código {other}, "
            "se houver"
        )
    due = tax + carried.pop(code, ZERO)
    rounding = rules.get("money_rounding", start)
    payable = quantize_cents(due, str(rounding.value))
    if payable != due and rounding.unverified:
        doubtful.append("arredondamento dos centavos")

    darf = None
    carryover = ZERO
    minimum, _ = rules.decimal_rule("minimum_darf", start)
    if payable >= minimum:
        darf = CryptoDarf(code, f"{year:04d}-{month:02d}", due_date(year, month), payable)
        if not code_rule.verified:
            doubtful.append(
                "código do DARF: em abril de 2026 a Receita criou o código 1897, mas a agenda "
                "de 29/05/2026 ainda trazia só o 4600"
            )
    elif payable > ZERO:
        carryover = carried[code] = payable
        warnings.append(
            f"imposto de R$ {brl_text(payable)} abaixo do mínimo; acumulado para o mês seguinte"
        )
    if doubtful:
        warnings.insert(0, f"{rules.UNVERIFIED}: regras não confirmadas: {'; '.join(doubtful)}")
    return CryptoMonth(
        month=f"{year:04d}-{month:02d}",
        sales=tuple(sales),
        sales_total=total,
        sales_abroad=abroad,
        gains=gains,
        losses=losses,
        exempt=exempt,
        taxable=taxable,
        tax=tax,
        carryover=carryover,
        darf=darf,
        warnings=tuple(warnings),
    )


def _report_notes(rows: Sequence[CryptoRow], year: int) -> list[str]:
    """Months over the limit of the monthly report that the investor sends."""
    notes = []
    for month in range(1, 13):
        total = sum(
            (
                row.value
                for row in rows
                if (row.date.year, row.date.month) == (year, month)
                and row.place is not CryptoPlace.BRAZIL
                and row.kind is not CryptoKind.OPENING
            ),
            ZERO,
        )
        start = date(year, month, 1)
        limit = crypto_amount("crypto_report_limit", start)
        if total > limit:
            name = "DeCripto" if start >= date(2026, 7, 1) else "declaração da IN RFB 1.888/2019"
            notes.append(
                f"{month:02d}/{year}: R$ {brl_text(total)} em operações sem corretora brasileira, "
                f"acima de R$ {brl_text(limit)}. Você mesmo deve informá-las à Receita "
                f"({name}, no e-CAC) até {due_date(year, month):%d/%m/%Y}"
            )
    return notes


def _holdings(book: _Book, year: int) -> tuple[CryptoHolding, ...]:
    minimum = crypto_amount("crypto_return_minimum", date(year, 12, 31))
    return tuple(
        CryptoHolding(
            asset=asset,
            quantity=held.quantity,
            total_cost=held.cost,
            group=RETURN_GROUP,
            code=RETURN_CODES.get(asset),
            in_return=held.cost >= minimum,
        )
        for asset, held in sorted(book.balances.items())
        if held.quantity > ZERO
    )


def assess_crypto(rows: Sequence[CryptoRow], year: int, today: date) -> CryptoYear:
    """Months, tax and balances of ``year``. ``rows`` keep the order of the file."""
    if year < FIRST_YEAR:
        raise UnsupportedOperationError(
            f"criptoativos em {year}",
            f"o cálculo começa em {FIRST_YEAR}; antes, as vendas no exterior tinham a mesma regra",
        )
    if year > today.year:
        raise UnsupportedOperationError(f"criptoativos em {year}", "o ano ainda não começou")
    _check_order(rows)
    end = date(year, 12, 31)
    book, sales = _run(rows, end)
    _check_band(sales, year)

    carried: dict[str, Decimal] = {}
    months: list[CryptoMonth] = []
    for current in range(FIRST_YEAR, year + 1):
        for month in range(1, 13):
            of_month = [s for s in sales if (s.date.year, s.date.month) == (current, month)]
            if not of_month:
                continue
            abroad = sum(
                (
                    row.value
                    for row in rows
                    if row.place is CryptoPlace.ABROAD
                    and row.is_sale
                    and (row.date.year, row.date.month) == (current, month)
                ),
                ZERO,
            )
            result = _month(current, month, of_month, abroad, carried)
            if current == year:
                months.append(result)

    warnings = _report_notes(rows, year)
    holdings = _holdings(book, year)
    kept_abroad = {
        name
        for row in rows
        if row.place is CryptoPlace.ABROAD and row.date <= end
        for name in (row.asset, row.new_asset)
    }
    if both := [h.asset for h in holdings if h.asset in kept_abroad]:
        warnings.append(
            f"{', '.join(both)}: o custo mostrado é só o da parte no Brasil; some a do exterior "
            "para saber se passa do mínimo da declaração"
        )
    if year > LAST_CHECKED_YEAR:
        warnings.append(
            f"as regras foram conferidas na lei em vigor em dezembro de {LAST_CHECKED_YEAR}; "
            f"confira se algo mudou para {year}"
        )
    set_apart = tuple(
        f"{row.source}: {row.kind} de {row.asset} no exterior segue a Lei 14.754/2023 (15% na "
        "declaração anual, sem isenção) e não entra neste cálculo"
        for row in rows
        if row.place is CryptoPlace.ABROAD and row.date <= end
    )
    return CryptoYear(year, today > end, tuple(months), holdings, set_apart, tuple(warnings))
