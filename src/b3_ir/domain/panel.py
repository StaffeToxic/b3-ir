"""The year month by month, for charts and for the "Renda Variável" form.

Results here are per loss group, before offsetting earlier losses and with the exempt
gain taken out: what Receita Federal's form asks for in each month.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from b3_ir.domain.assessment import BUCKET_COMMON, BUCKET_DAY, BUCKET_FII, assess_years
from b3_ir.domain.explain import carry_into, explain
from b3_ir.domain.models import IncomeEntry, IncomeKind, PriorBalance, PriorLoss, TradeType
from b3_ir.domain.positions import RealizedResult
from b3_ir.money import ZERO

BUCKETS = (BUCKET_COMMON, BUCKET_DAY, BUCKET_FII)


@dataclass(frozen=True, slots=True)
class PanelMonth:
    month: str
    results: dict[str, Decimal]  # per loss group
    exempt: Decimal
    losses: dict[str, Decimal]  # to offset, at the end of the month
    irrf_common: Decimal
    irrf_day_trade: Decimal
    stock_sales: Decimal  # counted against the exemption limit
    exemption_limit: Decimal | None  # None in a month without sales
    income: dict[str, Decimal]


@dataclass(frozen=True, slots=True)
class YearPanel:
    year: int
    opening_losses: dict[str, Decimal]  # at 31/12 of the year before
    months: tuple[PanelMonth, ...]  # always the twelve months


def build_panel(
    realized: Sequence[RealizedResult],
    income: Iterable[IncomeEntry],
    year: int,
    prior_losses: Sequence[PriorBalance] = (),
) -> YearPanel:
    received = [item for item in income if item.payment_date.year == year]
    assessed = {m.month for m in assess_years(realized, year, prior_losses)[year]}
    start = carry_into(realized, year, 1, prior_losses)
    opening = {bucket: start.loss(bucket) for bucket in BUCKETS}
    losses = dict(opening)
    months = []
    for number in range(1, 13):
        month = f"{year:04d}-{number:02d}"
        results = dict.fromkeys(BUCKETS, ZERO)
        exempt = sales = ZERO
        limit = None
        if month in assessed:
            step = explain(realized, year, number, prior_losses)
            results |= {bucket.bucket: bucket.result for bucket in step.buckets}
            exempt = step.assessment.exempt
            losses = dict(step.assessment.loss_balances)
            sales, limit = step.exemption.stock_sales, step.exemption.limit
        # A balance stated by the investor is known only from the end of its month on.
        for prior in prior_losses:
            if isinstance(prior, PriorLoss) and (prior.date.year, prior.date.month) == (
                year,
                number,
            ):
                losses[prior.bucket.value] = prior.amount
        in_month = [r for r in realized if (r.date.year, r.date.month) == (year, number)]
        months.append(
            PanelMonth(
                month=month,
                results=results,
                exempt=exempt,
                losses=dict(losses),
                irrf_common=_irrf(in_month, TradeType.SWING),
                irrf_day_trade=_irrf(in_month, TradeType.DAY),
                stock_sales=sales,
                exemption_limit=limit,
                income={
                    kind.value: sum(
                        (
                            item.gross
                            for item in received
                            if item.kind is kind and item.payment_date.month == number
                        ),
                        ZERO,
                    )
                    for kind in IncomeKind
                },
            )
        )
    return YearPanel(year=year, opening_losses=opening, months=tuple(months))


def _irrf(results: Iterable[RealizedResult], trade_type: TradeType) -> Decimal:
    return sum((r.irrf for r in results if r.trade_type is trade_type), ZERO)
