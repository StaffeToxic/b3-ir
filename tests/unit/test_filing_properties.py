"""The guide, the panel and the package must agree with the assessment on any portfolio."""

import io
import zipfile
from datetime import date, timedelta
from decimal import Decimal

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from b3_ir.domain.assessment import assess_years
from b3_ir.domain.darfs import DarfState
from b3_ir.domain.models import DarfPayment, IncomeEntry, IncomeKind, Operation, Side
from b3_ir.inputs import Inputs
from b3_ir.money import ZERO, quantize_cents
from b3_ir.overview import Overview
from b3_ir.report.package import build_package

TICKERS = ("PETR4", "ITSA4", "BOVA11", "HGLG11")
START = date(2024, 1, 2)
TODAY = date(2026, 12, 25)

trade = st.tuples(
    st.integers(0, 900),  # days after START
    st.sampled_from(TICKERS),
    st.booleans(),
    st.integers(1, 2000),
    st.decimals("0.01", "90", places=2),
    st.decimals("0", "15", places=2),
)


def portfolio(rows: list[tuple[int, str, bool, int, Decimal, Decimal]]) -> Inputs:
    """Trades in date order; a sale never exceeds what was bought on earlier days."""
    held: dict[str, int] = dict.fromkeys(TICKERS, 0)
    operations = []
    for days, ticker, buy, quantity, price, costs in sorted(rows, key=lambda r: r[0]):
        if not buy:
            quantity = min(quantity, held[ticker])
            if quantity == 0:
                continue
        held[ticker] += quantity if buy else -quantity
        day = START + timedelta(days=days)
        side = Side.BUY if buy else Side.SELL
        irrf = ZERO if buy else Decimal("0.01")
        operations.append(
            Operation(
                day, day, ticker, side, Decimal(quantity), price, costs, irrf, "t", broker="x"
            )
        )
    income = [
        IncomeEntry(op.trade_date, op.ticker, IncomeKind.DIVIDEND, op.costs, ZERO, "t")
        for op in operations
        if op.ticker == "PETR4"
    ]
    return Inputs(operations=operations, income=income)


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(trade, min_size=1, max_size=25))
def test_every_view_agrees_with_the_assessment(
    rows: list[tuple[int, str, bool, int, Decimal, Decimal]],
) -> None:
    inputs = portfolio(rows)
    if not inputs.operations:
        return
    overview = Overview.build(inputs, TODAY)
    assessed = assess_years(overview.ledger.realized, overview.years[-1])
    previous = None
    for year in overview.years:
        view = overview.year(year)
        months = {m.month: m for m in assessed.get(year, [])}
        if previous is not None:
            assert view.panel.opening_losses == previous.months[-1].losses
        previous = view.panel
        for month in view.panel.months:
            found = months.get(month.month)
            total = sum(month.results.values(), ZERO) + month.exempt
            expected = sum(found.results.values(), ZERO) if found else ZERO
            # Sums of repeating decimals may differ in the 28th digit.
            assert abs(total - expected) < Decimal("1e-9")
            if found:
                assert month.losses == found.loss_balances
        gains = [e.values[0].amount for e in view.guide.entries if e.id == "ganhos-isentos"]
        exempt = quantize_cents(sum((m.exempt for m in months.values()), ZERO), "half_up")
        assert gains == ([exempt] if any(m.exempt for m in months.values()) else [])
        cost = sum((a.cost for a in view.report.assets), ZERO)
        shown = [e.values[1].amount for e in view.guide.entries if e.id.startswith("bem-")]
        assert abs(sum((v for v in shown if v), ZERO) - cost) <= Decimal("0.005") * len(shown)
        with zipfile.ZipFile(io.BytesIO(build_package(overview, year))) as archive:
            assert archive.testzip() is None


@settings(max_examples=60, deadline=None)
@given(st.lists(trade, min_size=1, max_size=25))
def test_paying_every_darf_on_time_leaves_none_open(
    rows: list[tuple[int, str, bool, int, Decimal, Decimal]],
) -> None:
    inputs = portfolio(rows)
    first = Overview.build(inputs, TODAY)
    paid = portfolio(rows)
    paid.payments = [
        DarfPayment(s.darf.due_date, s.darf.period, s.darf.amount, ZERO, "t") for s in first.darfs
    ]
    again = Overview.build(paid, TODAY)
    assert all(s.state is DarfState.PAID and not s.notes for s in again.darfs)
    assert not any("DARF pago" in warning for warning in paid.warnings)
