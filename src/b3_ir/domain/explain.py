"""How the tax of one month was computed, as structured data (spec 003, US5).

The numbers come from ``assess_month``: this module runs it, derives the intermediate
steps from its inputs, carry state and output, and refuses to return an explanation
that does not lead to the same tax and DARF.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir import rules
from b3_ir.domain.assessment import (
    _COMMON,
    _DAY,
    _RATE_RULE,
    BUCKET_COMMON,
    BUCKET_DAY,
    BUCKET_FII,
    CarryState,
    assess_month,
    assess_year,
    category_of,
    may_be_exempt,
    monthly_total,
    opening_carry,
)
from b3_ir.domain.models import (
    AssetClass,
    Category,
    Darf,
    MonthlyAssessment,
    PriorBalance,
    TradeType,
)
from b3_ir.domain.positions import RealizedResult
from b3_ir.errors import B3IRError
from b3_ir.money import ZERO, quantize_cents

_BUCKET_CATEGORIES: dict[str, tuple[Category, ...]] = {
    BUCKET_COMMON: (Category.STOCK_SWING, *_COMMON),
    BUCKET_DAY: _DAY,
    BUCKET_FII: (Category.FII, Category.FIAGRO),
}
_LOSS_RULE = {
    BUCKET_COMMON: "loss_offset_common",
    BUCKET_DAY: "loss_offset_day_trade",
    BUCKET_FII: "loss_offset_fii",
}
# Regrouping sums of repeating decimals may change the 28th significant digit.
_TOLERANCE = Decimal("1e-9")


class ExplanationMismatchError(B3IRError):
    """The steps do not reproduce the assessment: an internal bug, never shown as a result."""


class ExemptionStatus(StrEnum):
    APPLIED = "aplicada"
    ABOVE_LIMIT = "acima_do_limite"
    NO_GAIN = "sem_lucro"
    NO_SALES = "sem_vendas_de_acoes"


@dataclass(frozen=True, slots=True)
class RuleRef:
    id: str
    source: str
    verified: bool


@dataclass(frozen=True, slots=True)
class TradeStep:
    date: date
    ticker: str
    asset_class: AssetClass
    trade_type: TradeType
    category: Category
    exercise: bool
    unknown_cost: bool  # no result: ``cost_basis`` means nothing
    sale_value: Decimal
    cost_basis: Decimal  # acquisition cost plus the costs of the sale
    result: Decimal
    irrf: Decimal
    rules: tuple[RuleRef, ...]


@dataclass(frozen=True, slots=True)
class CategoryStep:
    category: Category
    result: Decimal


@dataclass(frozen=True, slots=True)
class ExemptionStep:
    status: ExemptionStatus
    stock_sales: Decimal
    limit: Decimal
    stock_result: Decimal
    exempt: Decimal
    rules: tuple[RuleRef, ...]


@dataclass(frozen=True, slots=True)
class BucketStep:
    """Loss offset, rate and tax of one group whose losses share a balance."""

    bucket: str
    result: Decimal  # after taking the exempt gain out
    opening_loss: Decimal
    loss_used: Decimal
    closing_loss: Decimal
    taxable: Decimal
    rate: Decimal
    tax: Decimal
    rules: tuple[RuleRef, ...]


@dataclass(frozen=True, slots=True)
class IrrfStep:
    opening: Decimal
    withheld: Decimal
    used: Decimal
    closing: Decimal
    rules: tuple[RuleRef, ...]


@dataclass(frozen=True, slots=True)
class PaymentStep:
    tax: Decimal
    irrf_used: Decimal
    tax_due: Decimal
    carried_in: Decimal
    total: Decimal
    payable: Decimal  # total rounded to cents
    minimum: Decimal
    carried_out: Decimal
    darf: Darf | None
    rules: tuple[RuleRef, ...]

    @property
    def rounded(self) -> bool:
        return self.payable != self.total


@dataclass(frozen=True, slots=True)
class MonthExplanation:
    month: str
    trades: tuple[TradeStep, ...]
    categories: tuple[CategoryStep, ...]
    exemption: ExemptionStep
    buckets: tuple[BucketStep, ...]
    irrf: IrrfStep
    payment: PaymentStep
    assessment: MonthlyAssessment

    def rule_refs(self) -> Iterator[RuleRef]:
        for trade in self.trades:
            yield from trade.rules
        yield from self.exemption.rules
        for bucket in self.buckets:
            yield from bucket.rules
        yield from self.irrf.rules
        yield from self.payment.rules

    @property
    def unverified(self) -> bool:
        return any(not ref.verified for ref in self.rule_refs())


def carry_into(
    realized: Sequence[RealizedResult],
    year: int,
    month: int,
    prior_losses: Sequence[PriorBalance] = (),
) -> CarryState:
    """Balances at the start of a month."""
    start = date(year, month, 1)
    state = opening_carry(realized, [p for p in prior_losses if p.date < start])
    past = [r for r in realized if r.date < start]
    for previous in range(min((r.date.year for r in past), default=year), year):
        _, state = assess_year(past, previous, state)
    # Not assess_year: it drops the IRRF balance, which only happens at the end of a year.
    for m in sorted({r.date.month for r in past if r.date.year == year}):
        _, state = assess_month(year, m, _in_month(past, year, m), state)
    return state


def explain(
    realized: Iterable[RealizedResult],
    year: int,
    month: int,
    prior_losses: Sequence[PriorBalance] = (),
) -> MonthExplanation:
    """Explain one month of a ledger, with the balances carried from the earlier ones."""
    items = list(realized)
    carry = carry_into(items, year, month, prior_losses)
    return explain_month(year, month, _in_month(items, year, month), carry)


def explain_month(
    year: int, month: int, results: Iterable[RealizedResult], carry: CarryState
) -> MonthExplanation:
    """Same inputs as ``assess_month``; returns its steps."""
    items = list(results)
    on = date(year, month, 1)
    assessment, closing = assess_month(year, month, items, carry)
    buckets = tuple(_buckets(year, month, items, carry, assessment))
    explanation = MonthExplanation(
        month=assessment.month,
        trades=tuple(_trade(item, on) for item in items),
        categories=tuple(
            CategoryStep(category, assessment.results[category])
            for category in Category
            if any(category_of(item) is category for item in items)
        ),
        exemption=_exemption(items, assessment, on),
        buckets=buckets,
        irrf=_irrf(items, carry, assessment, closing, on),
        payment=_payment(sum((b.tax for b in buckets), ZERO), carry, assessment, on),
        assessment=assessment,
    )
    _check(explanation)
    return explanation


def _in_month(items: Iterable[RealizedResult], year: int, month: int) -> list[RealizedResult]:
    return [r for r in items if (r.date.year, r.date.month) == (year, month)]


def _refs(on: date, *rule_ids: str) -> tuple[RuleRef, ...]:
    found = (rules.get(rule_id, on).rule for rule_id in rule_ids)
    return tuple(RuleRef(rule.id, rule.source, rule.verified) for rule in found)


def _trade(item: RealizedResult, on: date) -> TradeStep:
    if item.asset_class is AssetClass.FUTURE:
        rule_ids = ["futures_result"]
        if item.trade_type is TradeType.DAY:
            rule_ids.append("day_trade_matching")
    elif item.trade_type is TradeType.DAY:
        rule_ids = ["day_trade_matching"]
    elif item.asset_class is AssetClass.OPTION:
        rule_ids = ["option_premium"]
    elif item.exercise:
        rule_ids = ["average_cost", "option_premium"]
    elif item.asset_class is AssetClass.RIGHT:
        rule_ids = ["average_cost", "subscription_right_sale"]
    else:
        rule_ids = ["average_cost"]
    return TradeStep(
        date=item.date,
        ticker=item.ticker,
        asset_class=item.asset_class,
        trade_type=item.trade_type,
        category=category_of(item),
        exercise=item.exercise,
        unknown_cost=item.unknown_cost,
        sale_value=item.sale_value,
        cost_basis=item.sale_value - item.result,
        result=item.result,
        irrf=item.irrf,
        rules=_refs(on, *rule_ids),
    )


def _exemption(
    items: list[RealizedResult], assessment: MonthlyAssessment, on: date
) -> ExemptionStep:
    eligible = [item for item in items if may_be_exempt(item)]
    sales = sum((item.sale_value for item in eligible), ZERO)
    gain = sum((item.result for item in eligible), ZERO)
    limit, _ = rules.decimal_rule("stock_sale_exemption_limit", on)
    if assessment.exempt > ZERO:
        status = ExemptionStatus.APPLIED
    elif not eligible:
        status = ExemptionStatus.NO_SALES
    elif sales > limit:
        status = ExemptionStatus.ABOVE_LIMIT
    else:
        status = ExemptionStatus.NO_GAIN
    return ExemptionStep(
        status=status,
        stock_sales=sales,
        limit=limit,
        stock_result=gain,
        exempt=assessment.exempt,
        rules=_refs(on, "stock_sale_exemption_limit"),
    )


def _buckets(
    year: int,
    month: int,
    items: list[RealizedResult],
    carry: CarryState,
    assessment: MonthlyAssessment,
) -> Iterator[BucketStep]:
    on = date(year, month, 1)
    for bucket, categories in _BUCKET_CATEGORIES.items():
        own = [item for item in items if category_of(item) in categories]
        opening = carry.loss(bucket)
        if not own and opening == ZERO:
            continue
        # The assessment has no tax per group, so the same function computes the group alone.
        alone, _ = assess_month(
            year,
            month,
            [replace(item, irrf=ZERO) for item in own],
            CarryState(losses=((bucket, opening),)),
        )
        result = sum((assessment.results.get(c, ZERO) for c in categories), ZERO)
        if bucket == BUCKET_COMMON:
            result -= assessment.exempt
        closing = assessment.loss_balances[bucket]
        used = opening - closing if result >= ZERO else ZERO
        used_rules = []
        if result < ZERO or opening > ZERO:
            used_rules.append(_LOSS_RULE[bucket])
        if own:
            used_rules.append(_RATE_RULE[bucket])
        yield BucketStep(
            bucket=bucket,
            result=result,
            opening_loss=opening,
            loss_used=used,
            closing_loss=closing,
            taxable=max(result, ZERO) - used,
            rate=rules.decimal_rule(_RATE_RULE[bucket], on)[0],
            tax=alone.tax_due,
            rules=_refs(on, *used_rules),
        )


def _irrf(
    items: list[RealizedResult],
    carry: CarryState,
    assessment: MonthlyAssessment,
    closing: CarryState,
    on: date,
) -> IrrfStep:
    withheld = sum((item.irrf for item in items), ZERO)
    used_rules = []
    if any(item.irrf and item.trade_type is TradeType.SWING for item in items):
        used_rules.append("irrf_swing_rate")
    if any(item.irrf and item.trade_type is TradeType.DAY for item in items):
        used_rules.append("irrf_day_trade_rate")
    if withheld or carry.irrf:
        used_rules.append("irrf_offset")
    return IrrfStep(
        opening=carry.irrf,
        withheld=withheld,
        used=assessment.irrf_used,
        closing=closing.irrf,
        rules=_refs(on, *used_rules),
    )


def _payment(
    tax: Decimal, carry: CarryState, assessment: MonthlyAssessment, on: date
) -> PaymentStep:
    darf = assessment.darf
    total = monthly_total(assessment.tax_due, carry.tax_below_minimum)
    payable = darf.amount if darf else assessment.carryover
    used_rules = []
    if payable != total:
        used_rules.append("money_rounding")
    if assessment.carryover or carry.tax_below_minimum:
        used_rules.append("minimum_darf")
    if darf:
        used_rules += ["darf_code_variable_income", "darf_due_rule"]
    return PaymentStep(
        tax=tax,
        irrf_used=assessment.irrf_used,
        tax_due=assessment.tax_due,
        carried_in=carry.tax_below_minimum,
        total=total,
        payable=payable,
        minimum=rules.decimal_rule("minimum_darf", on)[0],
        carried_out=assessment.carryover,
        darf=darf,
        rules=_refs(on, *used_rules),
    )


def _check(explanation: MonthExplanation) -> None:
    """Redo the arithmetic a reader would do with the steps and compare with the assessment.

    Tax and DARF must match exactly; the steps regrouped for display, within a tolerance
    far below a cent.
    """
    assessment, payment = explanation.assessment, explanation.payment
    exemption, irrf = explanation.exemption, explanation.irrf
    rounding = str(rules.get("money_rounding", date.fromisoformat(f"{explanation.month}-01")).value)
    checks = {
        "resultado por tipo": all(
            sum((t.result for t in explanation.trades if t.category is c.category), ZERO)
            == c.result
            for c in explanation.categories
        ),
        "isenção": (exemption.status is ExemptionStatus.APPLIED)
        == (exemption.stock_result > ZERO and exemption.stock_sales <= exemption.limit),
        "prejuízo": all(
            _close(b.opening_loss - b.loss_used + max(-b.result, ZERO), b.closing_loss)
            for b in explanation.buckets
        ),
        "imposto por grupo": all(_close(b.taxable * b.rate, b.tax) for b in explanation.buckets),
        "IRRF": irrf.used == min(payment.tax, irrf.withheld + irrf.opening),
        "imposto do mês": payment.tax - irrf.used == assessment.tax_due,
        "valor a pagar": quantize_cents(
            monthly_total(payment.tax_due, payment.carried_in), rounding
        )
        == payment.payable,
        "DARF": (payment.darf is not None)
        == (payment.payable > ZERO and payment.payable >= payment.minimum),
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise ExplanationMismatchError(
            f"erro interno: a explicação de {explanation.month} não confere com a apuração "
            f"({', '.join(failed)}); relate o problema no repositório do b3-ir"
        )


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= _TOLERANCE
