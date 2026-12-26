"""Monthly assessment: exemption, loss offsetting, IRRF, minimum DARF (FR-008, FR-009).

Every constant comes from b3_ir.rules; while a rule is unverified the month carries
an ``UNVERIFIED`` warning (Constitution I).
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from b3_ir import rules
from b3_ir.domain.models import (
    AssetClass,
    Category,
    Darf,
    LossBucket,
    MonthlyAssessment,
    PriorBalance,
    PriorTax,
    TradeType,
)
from b3_ir.domain.positions import RealizedResult
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO, brl_text, quantize_cents

BUCKET_COMMON = LossBucket.COMMON.value
BUCKET_DAY = LossBucket.DAY_TRADE.value
BUCKET_FII = LossBucket.FII.value

# IN RFB 1.585/2015, art. 63, §§ 4º and 5º: monthly withholding up to this is waived.
IRRF_WAIVER = Decimal("1.00")
REPEATING_DECIMAL_NOISE = Decimal("1e-12")

_RATE_RULE = {
    BUCKET_COMMON: "stock_swing_rate",
    BUCKET_DAY: "day_trade_rate",
    BUCKET_FII: "fii_rate",
}


@dataclass(frozen=True, slots=True)
class CarryState:
    """Balances carried from one month to the next (and across years)."""

    losses: tuple[tuple[str, Decimal], ...] = (
        (BUCKET_COMMON, ZERO),
        (BUCKET_DAY, ZERO),
        (BUCKET_FII, ZERO),
    )
    irrf: Decimal = ZERO
    tax_below_minimum: Decimal = ZERO

    def loss(self, bucket: str) -> Decimal:
        return dict(self.losses).get(bucket, ZERO)


# (swing, day trade) category of each class. FII and Fiagro have a single one: both
# kinds of trade are taxed at 20% and the losses of the two funds share one balance
# (Receita Federal, Manual do ReVar, group "FII/Fiagro").
_CATEGORIES = {
    AssetClass.STOCK: (Category.STOCK_SWING, Category.STOCK_DAY),
    AssetClass.ETF: (Category.ETF_SWING, Category.ETF_DAY),
    AssetClass.BDR: (Category.BDR_SWING, Category.BDR_DAY),
    AssetClass.OPTION: (Category.OPTION_SWING, Category.OPTION_DAY),
    AssetClass.RIGHT: (Category.RIGHT_SWING, Category.RIGHT_DAY),
    AssetClass.FUTURE: (Category.FUTURE_SWING, Category.FUTURE_DAY),
    AssetClass.FII: (Category.FII, Category.FII),
    AssetClass.FIAGRO: (Category.FIAGRO, Category.FIAGRO),
}
_COMMON = (
    Category.ETF_SWING,
    Category.BDR_SWING,
    Category.OPTION_SWING,
    Category.RIGHT_SWING,
    Category.FUTURE_SWING,
)
_DAY = (
    Category.STOCK_DAY,
    Category.ETF_DAY,
    Category.BDR_DAY,
    Category.OPTION_DAY,
    Category.RIGHT_DAY,
    Category.FUTURE_DAY,
)
# Listed only in the months that have them, so the other reports do not change.
LISTED_WHEN_USED = frozenset({Category.FUTURE_SWING, Category.FUTURE_DAY})


def category_of(result: RealizedResult) -> Category:
    swing, day = _CATEGORIES[result.asset_class]
    return day if result.trade_type is TradeType.DAY else swing


def may_be_exempt(result: RealizedResult) -> bool:
    """Ordinary sale of shares, the only one the R$ 20,000 exemption covers.

    Shares delivered in an option exercise are outside it (IN RFB 1.585/2015, art. 59,
    § 2º, IV). So are units, which are certificates of deposit of shares: exemptions are
    read literally (CTN, art. 111, II) and this one leaves out securities "analogous to
    shares" (Solução de Consulta Cosit 166/2021, item 18).
    """
    return category_of(result) is Category.STOCK_SWING and not (result.exercise or is_unit(result))


def is_unit(result: RealizedResult) -> bool:
    return result.asset_class is AssetClass.STOCK and result.ticker.endswith("11")


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous/Meeus algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    month, day = divmod(h + k - 7 * m + 114, 31)
    return date(year, month, day + 1)


def _movable_bank_holidays(year: int) -> frozenset[date]:
    """Carnival Monday and Tuesday, Good Friday and Corpus Christi.

    Fixed-date national holidays are left out because none can be the last weekday of
    a month. Sources: Resolução CMN 4.880/2020, art. 6º (Carnival and Corpus Christi);
    ADE Corat 4/2024, which moved code 6015 to 28/03/2024 because of Good Friday.
    """
    easter = _easter(year)
    return frozenset(easter + timedelta(days=offset) for offset in (-48, -47, -2, 60))


def last_business_day(year: int, month: int) -> date:
    """Last day of the month on which a DARF can be paid at a bank.

    Banks do not serve the public on the last business day of the year (Resolução CMN
    4.880/2020, art. 3º), so in December the due date is the business day before it,
    as in the Agenda Tributária (code 6015 due on 30/12/2025 and 30/12/2026).
    """
    holidays = _movable_bank_holidays(year)

    def on_or_before(day: date) -> date:
        while day.weekday() >= 5 or day in holidays:
            day -= timedelta(days=1)
        return day

    last = on_or_before(date(year, month, calendar.monthrange(year, month)[1]))
    return on_or_before(last - timedelta(days=1)) if month == 12 else last


def due_date(year: int, month: int) -> date:
    return last_business_day(year + month // 12, month % 12 + 1)


class _Rules:
    """Rules resolved for one month, remembering which ones are unverified."""

    def __init__(self, on: date) -> None:
        self.on = on
        self.unverified: list[str] = []

    def number(self, rule_id: str) -> Decimal:
        value, unverified = rules.decimal_rule(rule_id, self.on)
        self.track(rule_id, unverified)
        return value

    def text(self, rule_id: str) -> str:
        resolved = rules.get(rule_id, self.on)
        self.track(rule_id, resolved.unverified)
        return str(resolved.value)

    def track(self, rule_id: str, unverified: bool) -> None:
        if unverified and rule_id not in self.unverified:
            self.unverified.append(rule_id)


def _offset(value: Decimal, loss: Decimal) -> tuple[Decimal, Decimal]:
    """Return (taxable, new loss balance) after offsetting carried losses."""
    if value < ZERO:
        return ZERO, loss - value
    used = min(loss, value)
    return value - used, loss - used


def _exemption_warnings(
    results: Sequence[RealizedResult], swing_sales: Decimal, limit: Decimal
) -> list[str]:
    """Doubt about an exemption that was applied; no official text settles it."""
    warnings = []
    day_sales = sum((r.sale_value for r in results if category_of(r) is Category.STOCK_DAY), ZERO)
    if swing_sales + day_sales > limit:
        warnings.append(
            f"{rules.UNVERIFIED}: isenção aplicada com R$ {brl_text(swing_sales)} em vendas "
            f"comuns de ações; com o day trade, são R$ {brl_text(swing_sales + day_sales)}, acima "
            "do limite. A IN RFB 1.585/2015 (art. 59, I) fala no total de vendas do mês e não diz "
            "se o day trade conta"
        )
    return warnings


def _unit_warnings(
    results: Sequence[RealizedResult], stock_sales: Decimal, stock_gain: Decimal, limit: Decimal
) -> list[str]:
    """Say that units are outside the exemption, when counting them as shares changes the tax."""
    units = [
        r for r in results if category_of(r) is Category.STOCK_SWING and is_unit(r)
        and not (r.exercise or r.unknown_cost)
    ]  # fmt: skip
    sales = sum((r.sale_value for r in units), ZERO)
    gain = sum((r.result for r in units), ZERO)
    exempt = max(stock_gain, ZERO) if stock_sales <= limit else ZERO
    exempt_as_shares = max(stock_gain + gain, ZERO) if stock_sales + sales <= limit else ZERO
    if exempt == exempt_as_shares:
        return []
    return [
        f"{rules.UNVERIFIED}: units ({', '.join(sorted({r.ticker for r in units}))}) calculadas "
        "sem a isenção de R$ 20 mil e fora desse limite: são certificados de depósito de ações, e "
        "a Receita lê a isenção como exclusiva de ações (Solução de Consulta Cosit 166/2021, item "
        "18). Nenhum texto oficial cita as units; confira com um contador"
    ]


def _unknown_cost_warnings(results: Sequence[RealizedResult]) -> list[str]:
    sold: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for item in results:
        if item.unknown_cost:
            sold[item.ticker] += item.sale_value
    if not sold:
        return []
    names = ", ".join(f"{ticker} (R$ {brl_text(value)})" for ticker, value in sorted(sold.items()))
    return [
        f"mês incompleto: vendas de {names} sem custo conhecido. O valor das ações conta no limite "
        "de isenção, mas o lucro ou prejuízo e o IRRF dessas vendas ficaram de fora"
    ]


def monthly_total(tax_due: Decimal, carried_in: Decimal) -> Decimal:
    """Amount to round to cents, without the noise of average prices.

    A repeating decimal leaves 29.065 as 29.06499..., which would be rounded down.
    """
    total = tax_due + carried_in
    # Beyond this there are not enough digits left for the cleaning.
    return total.quantize(REPEATING_DECIMAL_NOISE) if total < 10**15 else total


def assess_month(
    year: int, month: int, results: Iterable[RealizedResult], carry: CarryState
) -> tuple[MonthlyAssessment, CarryState]:
    results = list(results)
    month_start = date(year, month, 1)
    r = _Rules(month_start)
    per_category: dict[Category, Decimal] = defaultdict(lambda: ZERO)
    stock_swing_sales = ZERO
    never_exempt = ZERO  # option exercises and units, inside the category of shares
    irrf = ZERO
    for item in results:
        category = category_of(item)
        per_category[category] += item.result
        irrf += item.irrf
        if category is Category.STOCK_SWING:
            if may_be_exempt(item):
                stock_swing_sales += item.sale_value
            else:
                never_exempt += item.result

    used = set(per_category)
    stock_swing = per_category[Category.STOCK_SWING] - never_exempt
    stock_gain = stock_swing
    exempt = ZERO
    limit = r.number("stock_sale_exemption_limit")
    if stock_swing > ZERO and stock_swing_sales <= limit:
        exempt, stock_swing = stock_swing, ZERO

    bucket_values = {
        BUCKET_COMMON: stock_swing + never_exempt + sum((per_category[c] for c in _COMMON), ZERO),
        BUCKET_DAY: sum((per_category[c] for c in _DAY), ZERO),
        BUCKET_FII: per_category[Category.FII] + per_category[Category.FIAGRO],
    }
    tax = ZERO
    losses: dict[str, Decimal] = {}
    for bucket, value in bucket_values.items():
        taxable, losses[bucket] = _offset(value, carry.loss(bucket))
        if taxable > ZERO:
            tax += taxable * r.number(_RATE_RULE[bucket])

    irrf_available = irrf + carry.irrf
    irrf_used = min(tax, irrf_available)
    tax_due = tax - irrf_used
    exact = monthly_total(tax_due, carry.tax_below_minimum)
    rounding = rules.get("money_rounding", month_start)
    payable = quantize_cents(exact, str(rounding.value))
    if payable != exact:
        r.track("money_rounding", rounding.unverified)

    warnings: list[str] = []
    darf: Darf | None = None
    carryover = ZERO
    if payable == ZERO:
        pass
    elif payable < r.number("minimum_darf"):
        carryover = payable
        warnings.append(
            f"imposto de R$ {brl_text(payable)} abaixo do mínimo; acumulado para o mês seguinte"
        )
    else:
        r.text("darf_due_rule")
        darf = Darf(
            code=r.text("darf_code_variable_income"),
            period=f"{year:04d}-{month:02d}",
            due_date=due_date(year, month),
            amount=payable,
        )
    if exempt > ZERO:
        warnings.extend(_exemption_warnings(results, stock_swing_sales, limit))
    warnings.extend(_unit_warnings(results, stock_swing_sales, stock_gain, limit))
    common_irrf = sum((i.irrf for i in results if i.trade_type is TradeType.SWING), ZERO)
    if ZERO < common_irrf <= IRRF_WAIVER:
        warnings.append(
            f"IRRF de R$ {brl_text(common_irrf)} no mês: até R$ 1,00 a retenção é dispensada "
            "(IN RFB 1.585/2015, art. 63, § 4º); confira se foi mesmo descontado"
        )
    warnings[:0] = _unknown_cost_warnings(results)
    if r.unverified:
        warnings.insert(0, f"{rules.UNVERIFIED}: regras não confirmadas: {', '.join(r.unverified)}")

    assessment = MonthlyAssessment(
        month=f"{year:04d}-{month:02d}",
        results={
            category: per_category[category]
            for category in Category
            if category not in LISTED_WHEN_USED or category in used
        },
        exempt=exempt,
        loss_balances=dict(losses),
        irrf_used=irrf_used,
        tax_due=tax_due,
        carryover=carryover,
        darf=darf,
        incomplete=False,
        warnings=tuple(warnings),
    )
    next_carry = replace(
        carry,
        losses=tuple(losses.items()),
        irrf=irrf_available - irrf_used,
        tax_below_minimum=carryover,
    )
    return assessment, next_carry


def assess_year(
    realized: Iterable[RealizedResult], year: int, opening: CarryState | None = None
) -> tuple[list[MonthlyAssessment], CarryState]:
    """Assess every month of ``year`` that has realized results, chaining the carry state."""
    by_month: dict[int, list[RealizedResult]] = defaultdict(list)
    for item in realized:
        if item.date.year == year:
            by_month[item.date.month].append(item)
    carry = opening or CarryState()
    assessments: list[MonthlyAssessment] = []
    for month in range(1, 13):
        if month not in by_month and carry.tax_below_minimum == ZERO:
            continue
        assessment, carry = assess_month(year, month, by_month.get(month, []), carry)
        assessments.append(assessment)
    if carry.irrf > ZERO:
        # Withheld tax does not carry into next year's monthly assessment: the 0.005%
        # balance goes to the annual return (Lei 11.033/2004, art. 2º, § 7º, III) and the
        # day-trade balance to a refund request (IN RFB 1.585/2015, art. 65, § 9º).
        note = (
            f"saldo de IRRF de R$ {brl_text(carry.irrf)} não compensado "
            f"em {year}: declaração de ajuste (0,005%) ou pedido de restituição (day trade)"
        )
        if assessments:
            last = assessments[-1]
            assessments[-1] = replace(last, warnings=(*last.warnings, note))
        carry = replace(carry, irrf=ZERO)
    return assessments, carry


def opening_carry(
    realized: Sequence[RealizedResult], prior_losses: Sequence[PriorBalance]
) -> CarryState:
    """Carry state made of the stated losses.

    A result on or before a stated date is refused, because the balance would already
    include it. No balance can then change between the stated dates and the first
    result, so all of them can be loaded before the first month, whatever their dates.
    """
    losses = dict(CarryState().losses)
    # A sale of unknown cost has no result to count twice.
    known = (r for r in realized if not r.unknown_cost)
    first = min(known, key=lambda r: r.date, default=None)
    tax = ZERO
    seen: set[LossBucket | None] = set()
    for prior in prior_losses:
        bucket = None if isinstance(prior, PriorTax) else prior.bucket
        kind = "imposto acumulado" if bucket is None else f"prejuízo anterior {bucket.upper()}"
        label = f"{kind} em {prior.date}"
        if bucket in seen:
            raise UnsupportedOperationError(label, "há mais de um saldo para o mesmo tipo")
        seen.add(bucket)
        if first is not None and first.date <= prior.date:
            raise UnsupportedOperationError(
                label,
                f"há resultado de {first.ticker} em {first.date}, até a data do saldo: ele "
                "seria contado duas vezes; mantenha só um dos dois",
            )
        if bucket is None:
            tax = prior.amount
        else:
            losses[bucket.value] = prior.amount
    return CarryState(losses=tuple(losses.items()), tax_below_minimum=tax)


def closing_carry(
    realized: Sequence[RealizedResult], year: int, prior_losses: Sequence[PriorBalance] = ()
) -> CarryState:
    """Balances at the end of ``year``, which the next one starts from."""
    carry = opening_carry(realized, prior_losses)
    for current in range(min((r.date.year for r in realized), default=year), year + 1):
        _, carry = assess_year(realized, current, carry)
    return carry


def assess_years(
    realized: Sequence[RealizedResult], year: int, prior_losses: Sequence[PriorBalance] = ()
) -> dict[int, list[MonthlyAssessment]]:
    """Assess every year from the first one with results through ``year``.

    The carry state goes from each year to the next, years without results included.
    ``year`` is always a key of the answer.
    """
    carry = opening_carry(realized, prior_losses)
    first = min((r.date.year for r in realized), default=year)
    assessed: dict[int, list[MonthlyAssessment]] = {}
    for current in range(min(first, year), year + 1):
        assessed[current], carry = assess_year(realized, current, carry)
    return assessed
