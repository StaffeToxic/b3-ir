"""IRPFM, Lei 9.250/1995, art. 16-A. Expected values computed by hand."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from b3_ir.domain.classify import classify
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.minimum_tax import (
    NO_REDUCTION,
    ExchangeIncome,
    MinimumTax,
    OtherAmounts,
    exchange_income,
    minimum_tax,
    verdict,
)
from b3_ir.domain.models import AssetClass, IncomeEntry, IncomeKind, Side
from b3_ir.errors import B3IRError, UnsupportedOperationError
from tests.unit.factories import op

D = Decimal
ZERO = D(0)


def exchange(**values: str) -> ExchangeIncome:
    names = ExchangeIncome.__dataclass_fields__
    return ExchangeIncome(**{name: D(values.get(name, "0")) for name in names})


def received(kind: IncomeKind, day: date, gross: str, ticker: str, tax: str = "0") -> IncomeEntry:
    return IncomeEntry(day, ticker, kind, D(gross), D(tax), "sintetico")


@pytest.mark.parametrize(
    ("income", "rate", "tax"),
    [
        ("600000", "0", "0"),  # "superior a": the limit itself is out
        ("660000", "0.01", "6600.00"),  # 660000 / 60000 - 10 = 1%
        ("900000", "0.05", "45000.00"),  # 900000 / 60000 - 10 = 5%
        ("1199999", "0.0999998333", "119999.70"),
        ("1200000", "0.10", "120000.00"),
        ("5000000", "0.10", "500000.00"),
    ],
)
def test_rate_of_the_law(income: str, rate: str, tax: str) -> None:
    result = minimum_tax(exchange(), OtherAmounts(income=D(income)), 2026)
    assert (round(result.rate, 10), result.gross_tax) == (D(rate), D(tax))


def test_order_of_the_deductions() -> None:
    income = exchange(
        net_gains="100000",
        exempt_gains="20000",
        dividends="300000",
        jcp="80000",
        fund_income="50000",
        tax_on_gains="15000",
        tax_on_jcp="14000",
        dividend_withholding="9000",
    )
    result = minimum_tax(income, OtherAmounts(D(400000), D(5000), D(1000)), 2026)
    # 100 + 20 + 300 + 80 + 400 = 900 thousand, without the 50 thousand of the funds: 5%.
    assert (result.base, result.gross_tax) == (D(900000), D("45000.00"))
    assert result.tax_paid == D("35000.00")  # 5 + 1 + 15 + 14 thousand
    assert (result.tax_due, result.balance) == (D("10000.00"), D("1000.00"))
    assert "R$ 1.000,00 a mais" in verdict(result)
    assert NO_REDUCTION in result.warnings
    assert any("FII" in warning for warning in result.warnings)


def test_withholding_above_the_tax_comes_back() -> None:
    income = exchange(dividends="660000", dividend_withholding="66000")
    result = minimum_tax(income, OtherAmounts(return_tax=D(10000)), 2026)
    # The tax paid (10000) covers the 6600 of minimum tax; it never becomes negative.
    assert (result.tax_due, result.balance) == (ZERO, D("-66000.00"))
    assert "R$ 66.000,00 a seu favor" in verdict(result)


def test_below_the_limit() -> None:
    result = minimum_tax(exchange(jcp="1000"), OtherAmounts(), 2026)
    assert "não há imposto mínimo" in verdict(result)


def test_dividends_left_out_by_the_law() -> None:
    income = exchange(dividends="300000", dividend_withholding="30000")
    other = OtherAmounts(D(600000), excluded_dividends=D(240000), dividend_withholding=D(6000))
    result = minimum_tax(income, other, 2026)
    assert (result.base, result.dividend_withholding) == (D(660000), D("6000.00"))
    with pytest.raises(B3IRError, match="retido sobre dividendos"):
        minimum_tax(income, OtherAmounts(D(600000), excluded_dividends=D(1)), 2026)
    with pytest.raises(B3IRError, match="passam dos dividendos"):
        minimum_tax(income, OtherAmounts(excluded_dividends=D(300001)), 2026)


def test_negative_amounts_are_refused() -> None:
    with pytest.raises(B3IRError, match="negativos"):
        OtherAmounts(income=D(-1))


def test_what_the_files_tell() -> None:
    trades = [
        op(date(2026, 1, 5), "PETR4", Side.BUY, "3000", "30"),
        op(date(2026, 2, 5), "PETR4", Side.SELL, "1000", "28"),  # loss 2000
        op(date(2026, 3, 5), "PETR4", Side.SELL, "1000", "35"),  # gain 5000, 3000 after the loss
        op(date(2026, 4, 6), "PETR4", Side.SELL, "500", "36"),  # 18000 sold: gain 3000 exempt
    ]
    income = [
        # PETR3 and PETR4 are one payer: 60000 in May, 10% of all of it.
        received(IncomeKind.DIVIDEND, date(2026, 5, 4), "40000", "PETR4"),
        received(IncomeKind.DIVIDEND, date(2026, 5, 20), "20000", "PETR3"),
        received(IncomeKind.DIVIDEND, date(2026, 6, 4), "50000", "PETR4"),  # not above the limit
        received(IncomeKind.JCP, date(2026, 6, 4), "1000", "ITSA4"),  # 17.5%
        received(IncomeKind.FII_INCOME, date(2026, 6, 4), "700", "HGLG11"),
        received(IncomeKind.DIVIDEND, date(2025, 6, 4), "9999", "PETR4"),
    ]
    operations, _ = classify(trades, {"PETR4": AssetClass.STOCK})
    result = exchange_income(build_ledger(operations, []).realized, income, 2026)
    assert (result.net_gains, result.exempt_gains) == (D(3000), D(3000))
    assert (result.dividends, result.jcp, result.fund_income) == (D(110000), D(1000), D(700))
    assert (result.tax_on_gains, result.tax_on_jcp) == (D(450), D(175))
    assert result.dividend_withholding == D(6000)


def test_there_was_no_minimum_tax_before_2026() -> None:
    with pytest.raises(UnsupportedOperationError, match="a partir de 2026"):
        exchange_income([], [], 2025)


amounts = st.decimals(min_value=0, max_value=10**9, places=2)


@given(income=amounts, more=amounts, paid=amounts, withheld=amounts)
def test_properties(income: Decimal, more: Decimal, paid: Decimal, withheld: Decimal) -> None:
    def tax(value: Decimal) -> MinimumTax:
        other = OtherAmounts(value, return_tax=paid, dividend_withholding=withheld)
        return minimum_tax(exchange(), other, 2026)

    low, high = tax(income), tax(income + more)
    # The text of the law, written another way: REND/60.000 - 10, in percent.
    percent = min(max(income / 60000 - 10, ZERO), D(10))
    assert abs(low.gross_tax - income * percent / 100) <= D("0.01")
    assert ZERO <= low.gross_tax <= high.gross_tax
    assert ZERO <= low.tax_due <= high.tax_due
    assert low.balance == low.tax_due - withheld
