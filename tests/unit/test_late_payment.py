"""Fine and interest of a late DARF (Lei 9.430/1996, art. 61), computed by hand."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from b3_ir.domain.late_payment import late_payment
from b3_ir.errors import B3IRError, UnsupportedOperationError
from b3_ir.selic import load_selic

D = Decimal
SELIC = {
    "2025-12": D("0.0122"),
    "2026-01": D("0.0116"),
    "2026-04": D("0.0109"),
    "2026-05": D("0.0107"),
    "2026-06": D("0.0112"),
    "2026-07": D("0.0122"),
}


@pytest.mark.parametrize("payment", [date(2026, 6, 30), date(2026, 6, 1)])
def test_on_time_has_no_additions(payment: date) -> None:
    result = late_payment(D("91.81"), date(2026, 6, 30), payment, {})
    assert (result.days_late, result.fine, result.interest) == (0, D(0), D(0))
    assert result.total == D("91.81")
    assert result.warnings == ()


def test_one_day_late_in_the_due_month_has_fine_but_no_interest() -> None:
    # Fine: 1000.00 x 1 x 0.33% = 3.30. Interest only starts on 1 July.
    result = late_payment(D("1000.00"), date(2026, 6, 10), date(2026, 6, 11), {})
    assert (result.days_late, result.fine_rate, result.fine) == (1, D("0.0033"), D("3.30"))
    assert (result.interest_rate, result.interest) == (D(0), D(0))
    assert result.total == D("1003.30")


def test_one_day_late_in_the_next_month_pays_one_percent() -> None:
    # Fine: 3.30. Interest: no full month in between, 1% of July = 10.00.
    result = late_payment(D("1000.00"), date(2026, 6, 30), date(2026, 7, 1), {})
    assert (result.fine, result.interest) == (D("3.30"), D("10.00"))
    assert result.total == D("1013.30")


@pytest.mark.parametrize(
    ("days", "rate"),
    [
        (60, "0.1980"),  # 60 x 0.33% = 19.80%
        (61, "0.20"),  # 61 x 0.33% = 20.13%, capped
        (62, "0.20"),
    ],
)
def test_fine_cap(days: int, rate: str) -> None:
    due = date(2026, 6, 30)
    result = late_payment(D("1000.00"), due, due + timedelta(days=days), SELIC)
    assert result.fine_rate == D(rate)
    assert result.fine == D(rate) * 1000


def test_several_months_are_added_not_compounded() -> None:
    # Apr 1.09 + May 1.07 + Jun 1.12 + 1.00 (July, payment month) = 4.28% -> 42.80
    # Compounding the same rates would give 4.35%.
    result = late_payment(D("1000.00"), date(2026, 3, 31), date(2026, 7, 15), SELIC)
    assert result.interest_rate == D("0.0428")
    assert result.interest == D("42.80")
    # 106 days: capped fine of 200.00, and the interest is not charged on it.
    assert (result.days_late, result.fine, result.total) == (106, D("200.00"), D("1242.80"))


def test_across_a_year_end() -> None:
    # Dec 1.22 + Jan 1.16 + 1.00 (February) = 3.38% -> 33.80
    # Days: 2 (Nov) + 31 + 31 + 10 = 74 -> capped fine
    result = late_payment(D("1000.00"), date(2025, 11, 28), date(2026, 2, 10), SELIC)
    assert (result.days_late, result.interest_rate) == (74, D("0.0338"))
    assert result.total == D("1233.80")


def test_rounded_amounts_carry_the_unverified_rounding_rule() -> None:
    # 41 days x 0.33% = 13.53%: 91.81 x 0.1353 = 12.421893 -> 12.42
    # Jul 1.22 + 1.00 = 2.22%: 91.81 x 0.0222 = 2.038182 -> 2.04
    result = late_payment(D("91.81"), date(2026, 6, 30), date(2026, 8, 10), SELIC)
    assert (result.fine, result.interest, result.total) == (D("12.42"), D("2.04"), D("106.27"))
    assert result.warnings == ("UNVERIFIED: regras não confirmadas: money_rounding",)


def test_exact_amounts_do_not_depend_on_rounding() -> None:
    result = late_payment(D("1000.00"), date(2026, 6, 30), date(2026, 8, 10), SELIC)
    assert result.warnings == ()


def test_missing_selic_month_is_refused() -> None:
    with pytest.raises(UnsupportedOperationError) as exc:
        late_payment(D("1000.00"), date(2026, 6, 30), date(2026, 10, 1), SELIC)
    assert "2026-08 a 2026-09" in str(exc.value)
    assert "atualizar_selic.py" in str(exc.value)


def test_non_positive_principal_is_refused() -> None:
    with pytest.raises(B3IRError):
        late_payment(D(0), date(2026, 6, 30), date(2026, 7, 1), SELIC)


@pytest.mark.parametrize(
    ("due", "percent"),
    [
        # Sicalc, "Taxa de juros Selic acumulada para pagamento", issued on 2026-12-01.
        (date(2005, 1, 31), "225.12"),
        (date(2015, 7, 31), "108.35"),
        (date(2020, 12, 30), "65.32"),
        (date(2025, 12, 30), "13.08"),
        (date(2026, 10, 30), "1.97"),
        (date(2026, 11, 30), "1.00"),
        (date(2026, 12, 1), "0.00"),
    ],
)
def test_interest_matches_the_official_sicalc_table(due: date, percent: str) -> None:
    result = late_payment(D("100.00"), due, date(2026, 12, 15), load_selic())
    assert result.interest == D(percent)


def test_bundled_selic_has_every_month_since_2005() -> None:
    months = list(load_selic())
    expected = [f"{2005 + i // 12}-{i % 12 + 1:02d}" for i in range(len(months))]
    assert months == expected
    assert months[-1] >= "2026-11"
