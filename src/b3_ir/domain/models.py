"""Domain models, per specs/001-ir-mvp/contracts/domain-api.md.

All models are immutable; money and quantities are Decimal; dates are datetime.date.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from b3_ir.domain.future_entries import FutureEntry
from b3_ir.domain.option_codes import is_option
from b3_ir.money import ZERO


class AssetClass(StrEnum):
    STOCK = "acao"
    FII = "fii"
    ETF = "etf"
    BDR = "bdr"
    FIAGRO = "fiagro"
    OPTION = "opcao"
    RIGHT = "direito"
    FUTURE = "futuro"


class Side(StrEnum):
    BUY = "compra"
    SELL = "venda"


class TradeType(StrEnum):
    SWING = "comum"
    DAY = "day_trade"


class EventKind(StrEnum):
    SPLIT = "desdobramento"
    REVERSE_SPLIT = "grupamento"
    BONUS = "bonificacao"
    SUBSCRIPTION = "subscricao"


class IncomeKind(StrEnum):
    DIVIDEND = "dividendo"
    JCP = "jcp"
    FII_INCOME = "rendimento_fii"
    LENDING_FEE = "aluguel"
    LENDING_REFUND = "reembolso"


class Category(StrEnum):
    STOCK_SWING = "acoes_comum"
    STOCK_DAY = "acoes_day_trade"
    FII = "fii"
    ETF_SWING = "etf_comum"
    ETF_DAY = "etf_day_trade"
    BDR_SWING = "bdr_comum"
    BDR_DAY = "bdr_day_trade"
    FIAGRO = "fiagro"
    OPTION_SWING = "opcoes_comum"
    OPTION_DAY = "opcoes_day_trade"
    RIGHT_SWING = "direitos_comum"
    RIGHT_DAY = "direitos_day_trade"
    FUTURE_SWING = "futuros_comum"
    FUTURE_DAY = "futuros_day_trade"


def _require_decimal(name: str, value: object) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} deve ser Decimal, recebido {type(value).__name__}")


def _require_non_negative(name: str, value: Decimal) -> None:
    _require_decimal(name, value)
    if value < ZERO:
        raise ValueError(f"{name} não pode ser negativo: {value}")


def _require_positive(name: str, value: Decimal) -> None:
    _require_decimal(name, value)
    if value <= ZERO:
        raise ValueError(f"{name} deve ser positivo: {value}")


@dataclass(frozen=True, slots=True)
class Operation:
    """A buy or sale. Parsers leave asset_class/trade_type as None; classify() fills them.

    ``broker`` identifies the intermediary institution: day trade only pairs
    operations at the same broker (Lei 9.959/2000, art. 8º, § 1º, I, a).
    """

    trade_date: date
    settlement_date: date
    ticker: str
    side: Side
    quantity: Decimal
    unit_price: Decimal
    costs: Decimal
    irrf: Decimal
    source: str
    asset_class: AssetClass | None = None
    trade_type: TradeType | None = None
    broker: str | None = None
    # Trade made by exercising an option: never day trade (IN RFB 1.585/2015, art. 65,
    # § 13, I) and, for sales, outside the R$ 20 mil exemption (art. 59, § 2º, IV).
    exercise: bool = False
    # The history of the ticker does not add up (e.g. a sale without its purchase), so
    # its swing sales count for the exemption limit but have no result.
    unknown_cost: bool = False

    def __post_init__(self) -> None:
        if not self.ticker or self.ticker != self.ticker.strip().upper():
            raise ValueError(f"ticker inválido: {self.ticker!r}")
        if self.quantity <= ZERO:
            raise ValueError(f"quantidade deve ser positiva: {self.quantity}")
        _require_non_negative("unit_price", self.unit_price)
        _require_non_negative("costs", self.costs)
        _require_non_negative("irrf", self.irrf)
        if self.settlement_date < self.trade_date:
            raise ValueError("liquidação anterior ao pregão")

    @property
    def gross_value(self) -> Decimal:
        return self.quantity * self.unit_price


@dataclass(frozen=True, slots=True)
class CorporateEvent:
    """Split, reverse split, bonus or subscription, as B3 reports it.

    ``quantity_delta`` is signed: positive for credits, negative for reverse splits
    (research.md D-R6-1). ``unit_cost`` is the cost given to each bonus share or the price
    paid for each subscribed one. ``asset_class`` is filled by load_inputs for
    subscriptions, which may open a position.
    """

    date: date
    ticker: str
    kind: EventKind
    quantity_delta: Decimal
    unit_cost: Decimal | None
    source: str
    asset_class: AssetClass | None = None

    def __post_init__(self) -> None:
        _require_decimal("quantity_delta", self.quantity_delta)
        if self.quantity_delta == ZERO:
            raise ValueError("evento sem variação de quantidade")
        expected_negative = self.kind is EventKind.REVERSE_SPLIT
        if (self.quantity_delta < ZERO) != expected_negative:
            raise ValueError(
                f"sinal de quantidade incompatível com {self.kind}: {self.quantity_delta}"
            )
        if self.kind is EventKind.BONUS:
            if self.unit_cost is None:
                raise ValueError("bonificação exige custo unitário atribuído")
            _require_non_negative("unit_cost", self.unit_cost)
        if self.kind is EventKind.SUBSCRIPTION:
            if self.unit_cost is None:
                raise ValueError("subscrição exige o preço pago por ação ou cota")
            _require_positive("preço da subscrição", self.unit_cost)


@dataclass(frozen=True, slots=True)
class OpeningPosition:
    """Position stated by the investor, as it was at the end of ``date``.

    ``asset_class`` is filled by load_inputs, as classify() does for operations.
    """

    date: date
    ticker: str
    quantity: Decimal
    unit_cost: Decimal
    source: str
    asset_class: AssetClass | None = None

    def __post_init__(self) -> None:
        _require_positive("quantidade", self.quantity)
        _require_non_negative("unit_cost", self.unit_cost)


@dataclass(frozen=True, slots=True)
class TickerChange:
    """Every share of ``ticker`` replaced by ``quantity`` shares of ``new_ticker``.

    ``new_asset_class`` is filled by load_inputs, as classify() does for operations.
    """

    date: date
    ticker: str
    new_ticker: str
    quantity: Decimal
    source: str
    new_asset_class: AssetClass | None = None

    def __post_init__(self) -> None:
        _require_positive("quantidade", self.quantity)
        if not self.new_ticker:
            raise ValueError("troca de ticker exige novo_ticker")
        if self.new_ticker == self.ticker:
            raise ValueError(f"novo_ticker igual ao antigo: {self.ticker}")


@dataclass(frozen=True, slots=True)
class CapitalReturn:
    """Cash returned to shareholders by a capital reduction; ``amount`` is the total."""

    date: date
    ticker: str
    amount: Decimal
    source: str

    def __post_init__(self) -> None:
        _require_positive("valor", self.amount)


class OptionEventKind(StrEnum):
    EXPIRY = "vencimento"
    EXERCISE = "exercicio"


@dataclass(frozen=True, slots=True)
class OptionEvent:
    """Expiry without exercise, or exercise, of part or all of an open position.

    The side (holder or writer) is not stated: it is the side of the open position.
    ``underlying_class`` is filled by load_inputs, as classify() does for operations.
    """

    date: date
    ticker: str
    kind: OptionEventKind
    quantity: Decimal
    strike: Decimal | None
    underlying: str | None
    source: str
    costs: Decimal = ZERO
    underlying_class: AssetClass | None = None

    def __post_init__(self) -> None:
        if not is_option(self.ticker):
            raise ValueError(f"não é um código de opção: {self.ticker!r}")
        if not isinstance(self.quantity, Decimal):
            raise TypeError("quantity deve ser Decimal")
        if self.quantity <= ZERO:
            raise ValueError(f"quantidade deve ser positiva: {self.quantity}")
        _require_non_negative("costs", self.costs)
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


PositionEvent = CorporateEvent | OpeningPosition | TickerChange | CapitalReturn
LedgerEvent = PositionEvent | OptionEvent | FutureEntry


class LossBucket(StrEnum):
    """Loss balances that never mix (IN RFB 1.585/2015, arts. 37, § 2º, 64 and 65, § 10).

    FII also holds the Fiagro losses, as in Receita Federal's ReVar.
    """

    COMMON = "comum"
    DAY_TRADE = "day_trade"
    FII = "fii"


@dataclass(frozen=True, slots=True)
class PriorLoss:
    """Loss balance of one bucket at the end of ``date``, stated as a positive amount."""

    date: date
    bucket: LossBucket
    amount: Decimal
    source: str

    def __post_init__(self) -> None:
        _require_positive("prejuízo", self.amount)
        if (self.date + timedelta(days=1)).day != 1:
            raise ValueError(
                f"prejuízo anterior deve ter a data do último dia de um mês: {self.date}"
            )


@dataclass(frozen=True, slots=True)
class PriorTax:
    """Tax below the minimum of the DARF, still to be paid at the end of ``date``."""

    date: date
    amount: Decimal
    source: str

    def __post_init__(self) -> None:
        _require_positive("imposto acumulado", self.amount)
        if (self.date + timedelta(days=1)).day != 1:
            raise ValueError(
                f"imposto acumulado deve ter a data do último dia de um mês: {self.date}"
            )


PriorBalance = PriorLoss | PriorTax


@dataclass(frozen=True, slots=True)
class DarfPayment:
    """A DARF the investor says was paid; ``additions`` is the fine plus the interest."""

    date: date
    period: str  # month of the assessment, YYYY-MM
    principal: Decimal
    additions: Decimal
    source: str

    def __post_init__(self) -> None:
        _require_positive("valor do DARF", self.principal)
        _require_non_negative("multa e juros", self.additions)
        try:
            first = date.fromisoformat(f"{self.period}-01")
        except ValueError:
            raise ValueError(f"mês do DARF inválido: {self.period!r}; use AAAA-MM") from None
        if self.date < first:
            raise ValueError(f"pagamento em {self.date:%d/%m/%Y}, antes do mês {self.period}")


@dataclass(frozen=True, slots=True)
class IncomeEntry:
    payment_date: date
    ticker: str
    kind: IncomeKind
    gross: Decimal
    withheld: Decimal
    source: str

    def __post_init__(self) -> None:
        _require_non_negative("gross", self.gross)
        _require_non_negative("withheld", self.withheld)


@dataclass(frozen=True, slots=True)
class Position:
    ticker: str
    asset_class: AssetClass
    quantity: Decimal
    total_cost: Decimal

    def __post_init__(self) -> None:
        _require_non_negative("quantity", self.quantity)
        _require_non_negative("total_cost", self.total_cost)

    @property
    def average_price(self) -> Decimal:
        if self.quantity == ZERO:
            return ZERO
        return self.total_cost / self.quantity


@dataclass(frozen=True, slots=True)
class Darf:
    code: str
    period: str
    due_date: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class MonthlyAssessment:
    month: str
    results: dict[Category, Decimal]
    exempt: Decimal
    loss_balances: dict[str, Decimal]
    irrf_used: Decimal
    tax_due: Decimal
    carryover: Decimal
    darf: Darf | None
    incomplete: bool
    warnings: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class AssetEntry:
    """One line of "Bens e Direitos": position at 31/12 of the previous and current year."""

    ticker: str
    asset_class: AssetClass
    quantity: Decimal
    cost_previous_year: Decimal
    cost: Decimal

    @property
    def average_price(self) -> Decimal:
        return self.cost / self.quantity if self.quantity else ZERO


@dataclass(frozen=True, slots=True)
class AnnualReport:
    year: int
    assets: tuple[AssetEntry, ...]
    monthly_table: tuple[MonthlyAssessment, ...]
    exempt_income: dict[str, Decimal]
    exclusive_income: dict[str, Decimal]
    warnings: tuple[str, ...] = field(default_factory=tuple)
