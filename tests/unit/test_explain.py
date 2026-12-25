"""Steps of an explained month, by hand and against the assessment."""

from datetime import date
from decimal import Decimal
from itertools import product

import pytest
from hypothesis import given
from hypothesis import strategies as st

from b3_ir.domain import explain as explain_module
from b3_ir.domain.assessment import (
    BUCKET_COMMON,
    BUCKET_DAY,
    BUCKET_FII,
    CarryState,
    assess_month,
    assess_year,
)
from b3_ir.domain.explain import (
    ExemptionStatus,
    ExplanationMismatchError,
    carry_into,
    explain,
    explain_month,
)
from b3_ir.domain.models import AssetClass, TradeType
from b3_ir.domain.positions import RealizedResult
from b3_ir.money import ZERO, quantize_cents
from b3_ir.report.explain_text import explanation_report

STOCK, ETF, FII, FIAGRO = AssetClass.STOCK, AssetClass.ETF, AssetClass.FII, AssetClass.FIAGRO
SWING, DAY = TradeType.SWING, TradeType.DAY


def res(
    day: date,
    result: str,
    sale_value: str,
    asset_class: AssetClass = STOCK,
    trade_type: TradeType = SWING,
    irrf: str = "0",
    exercise: bool = False,
) -> RealizedResult:
    return RealizedResult(
        day,
        "XXXX3",
        asset_class,
        trade_type,
        Decimal(sale_value),
        Decimal(result),
        Decimal(irrf),
        exercise,
    )


def test_loss_offset_irrf_and_darf() -> None:
    # Feb: loss 1,000. Mar: gain 5,000 on sales of 30,000 (> 20,000: not exempt), cost 25,000.
    # Taxable 5,000 - 1,000 = 4,000; 15% = 600; IRRF 0.25 + 1.50 = 1.75 -> 598.25.
    month = explain(
        [
            res(date(2026, 2, 10), "-1000", "5000", irrf="0.25"),
            res(date(2026, 3, 10), "5000", "30000", irrf="1.50"),
        ],
        2026,
        3,
    )
    assert month.trades[0].cost_basis == Decimal("25000")
    assert month.exemption.status is ExemptionStatus.ABOVE_LIMIT
    (common,) = month.buckets
    assert (common.opening_loss, common.loss_used, common.closing_loss) == (1000, 1000, 0)
    assert (common.taxable, common.rate, common.tax) == (4000, Decimal("0.15"), 600)
    assert (month.irrf.opening, month.irrf.withheld) == (Decimal("0.25"), Decimal("1.50"))
    assert (month.irrf.used, month.irrf.closing) == (Decimal("1.75"), 0)
    assert month.payment.darf is not None
    assert month.payment.darf.amount == Decimal("598.25")
    assert month.payment.darf.due_date == date(2026, 4, 30)


@pytest.mark.parametrize(
    ("sales", "status", "tax"),
    [
        # Exactly 20,000 is within the limit; one cent more taxes 1,000 * 15% = 150.
        ("20000.00", ExemptionStatus.APPLIED, 0),
        ("20000.01", ExemptionStatus.ABOVE_LIMIT, 150),
    ],
)
def test_exemption_limit(sales: str, status: ExemptionStatus, tax: int) -> None:
    month = explain([res(date(2026, 3, 10), "1000", sales)], 2026, 3)
    assert month.exemption.status is status
    assert month.payment.tax == tax


def test_exemption_not_applied_to_loss_exercise_and_etf() -> None:
    day = date(2026, 3, 10)
    assert explain([res(day, "-5", "10")], 2026, 3).exemption.status is ExemptionStatus.NO_GAIN
    others = [res(day, "100", "900", exercise=True), res(day, "100", "900", ETF)]
    month = explain(others, 2026, 3)
    assert month.exemption.status is ExemptionStatus.NO_SALES
    # Neither is exempt: (100 + 100) * 15% = 30.
    assert month.payment.tax == 30


def test_amount_below_minimum_carries_to_the_next_month() -> None:
    # Jan: 40 * 20% = 8.00 < 10 -> carried. Feb: 15 * 20% = 3.00 + 8.00 = 11.00.
    realized = [
        res(date(2026, 1, 5), "40", "500", FII),
        res(date(2026, 2, 5), "15", "500", FII),
    ]
    january = explain(realized, 2026, 1)
    assert (january.payment.carried_out, january.payment.darf) == (8, None)
    february = explain(realized, 2026, 2)
    assert (february.payment.tax_due, february.payment.carried_in) == (3, 8)
    assert february.payment.payable == 11
    text = explanation_report(february)
    assert "R$ 8,00 de meses anteriores" in text
    assert "DARF 6015: R$ 11,00" in text


def test_rounding_is_shown_as_unverified() -> None:
    # 100.03 * 15% = 15.0045 -> 15.00.
    month = explain([res(date(2026, 3, 10), "100.03", "500", ETF)], 2026, 3)
    assert (month.payment.total, month.payment.payable) == (Decimal("15.0045"), Decimal("15.00"))
    assert month.unverified
    assert "UNVERIFIED" in explanation_report(month)


def test_fiagro_loss_offsets_fii_gain() -> None:
    realized = [
        res(date(2026, 3, 10), "-40", "500", FIAGRO),
        res(date(2026, 3, 11), "140", "500", FII),
    ]
    month = explain(realized, 2026, 3)
    (bucket,) = [b for b in month.buckets if b.bucket == BUCKET_FII]
    assert (bucket.result, bucket.tax) == (Decimal("100"), Decimal("20"))
    assert not month.unverified


def test_irrf_balance_does_not_cross_the_year() -> None:
    realized = [res(date(2025, 12, 10), "-50", "500", irrf="2")]
    assert carry_into(realized, 2026, 1).irrf == ZERO
    assert carry_into(realized, 2026, 1).loss(BUCKET_COMMON) == 50
    assert "não passa para janeiro" in explanation_report(explain(realized, 2025, 12))


def test_month_without_sales_shows_the_balances() -> None:
    text = explanation_report(explain([res(date(2026, 2, 10), "-1000", "5000")], 2026, 4))
    assert "Não houve vendas em abril de 2026" in text
    assert "R$ 1.000,00" in text


def test_mismatch_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def wrong(*args: object) -> object:
        assessment, carry = assess_month(*args)  # type: ignore[arg-type]
        object.__setattr__(assessment, "tax_due", assessment.tax_due + 1)
        return assessment, carry

    monkeypatch.setattr(explain_module, "assess_month", wrong)
    with pytest.raises(ExplanationMismatchError, match="não confere"):
        explain_month(2026, 3, [res(date(2026, 3, 1), "9", "9", ETF)], CarryState())


amounts = st.decimals(min_value="0", max_value="1000000", places=2)
# Average prices often repeat: thirds exercise the last digits of the precision.
divisors = st.sampled_from([Decimal(1), Decimal(3), Decimal(7)])
exact = st.builds(lambda value, by: value / by, amounts, divisors)
signed = st.builds(lambda value, sign: value * sign, exact, st.sampled_from([1, -1]))
kinds = st.sampled_from(
    [(c, t, False) for c, t in product(AssetClass, TradeType)] + [(STOCK, SWING, True)]
)


def results(days: st.SearchStrategy[date]) -> st.SearchStrategy[list[RealizedResult]]:
    one = st.builds(
        lambda day, kind, sale, result, irrf: RealizedResult(
            day, "XXXX3", kind[0], kind[1], sale, result, irrf, kind[2]
        ),
        days,
        kinds,
        st.one_of(exact, st.decimals(min_value="0", max_value="9000", places=2)),
        signed,
        st.decimals(min_value="0", max_value="50", places=2),
    )
    return st.lists(one, max_size=8)


carries = st.builds(
    lambda losses, irrf, tax: CarryState(
        tuple(zip((BUCKET_COMMON, BUCKET_DAY, BUCKET_FII), losses, strict=True)),
        irrf,
        tax,
    ),
    st.tuples(exact, exact, exact),
    st.decimals(min_value="0", max_value="500", places=2),
    st.decimals(min_value="0", max_value="9.99", places=2),
)


@given(results(st.just(date(2026, 3, 10))), carries)
def test_steps_reproduce_the_assessment(items: list[RealizedResult], carry: CarryState) -> None:
    assessment, closing = assess_month(2026, 3, items, carry)
    month = explain_month(2026, 3, items, carry)
    tax = sum((b.tax for b in month.buckets), ZERO)
    tax_due = tax - min(tax, month.irrf.opening + month.irrf.withheld)
    assert tax_due == assessment.tax_due
    payable = quantize_cents(tax_due + month.payment.carried_in, "half_up")
    assert payable == (assessment.darf.amount if assessment.darf else assessment.carryover)
    assert month.payment.darf == assessment.darf
    assert month.irrf.closing == closing.irrf
    explanation_report(month)


@given(results(st.dates(date(2024, 1, 1), date(2026, 12, 31))))
def test_chaining_matches_the_monthly_report(items: list[RealizedResult]) -> None:
    carry: CarryState | None = None
    for year in (2024, 2025, 2026):
        assessments, carry = assess_year(items, year, carry)
        for assessment in assessments:
            month = explain(items, year, int(assessment.month[5:])).assessment
            assert (month.tax_due, month.darf) == (assessment.tax_due, assessment.darf)
            assert month.loss_balances == assessment.loss_balances
