"""BDR, Fiagro and refused funds from the input file to the DARF (spec 003, US1)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.domain.assessment import assess_year
from b3_ir.domain.classify import classify
from b3_ir.domain.models import AssetClass, Category, Side, TradeType
from b3_ir.domain.positions import RealizedResult, build_positions
from b3_ir.inputs import load_inputs
from tests.unit.factories import op


def realized(
    asset_class: AssetClass,
    result: str,
    month: int = 3,
    sale: str = "10000",
    exercise: bool = False,
) -> RealizedResult:
    return RealizedResult(
        date(2026, month, 10), "X", asset_class, TradeType.SWING, Decimal(sale), Decimal(result),
        Decimal(0), exercise,
    )  # fmt: skip


def test_bdr_gain_is_taxed_even_below_the_stock_exemption() -> None:
    # Sales of 10,000 (< 20,000) and gain of 1,000: 15% = 150. The exemption is for shares.
    (month,), _ = assess_year([realized(AssetClass.BDR, "1000")], 2026)
    assert month.exempt == 0
    assert month.tax_due == Decimal("150")
    assert month.results[Category.BDR_SWING] == Decimal("1000")


def test_bdr_loss_offsets_common_gains() -> None:
    months, _ = assess_year(
        [realized(AssetClass.BDR, "-400"), realized(AssetClass.ETF, "1000", month=4)], 2026
    )
    assert months[1].tax_due == Decimal("90")  # (1000 - 400) * 15%


def test_fiagro_is_taxed_at_20_percent_with_its_own_loss_balance() -> None:
    months, _ = assess_year(
        [
            realized(AssetClass.FII, "-500"),
            realized(AssetClass.FIAGRO, "1000", month=4),
        ],
        2026,
    )
    assert months[1].tax_due == Decimal("200")  # the FII loss is not used
    assert months[1].loss_balances["fii"] == Decimal("500")


def test_shares_delivered_in_an_exercise_are_not_exempt() -> None:
    # 300 from an ordinary small sale is exempt; 1,000 from the exercise pays 15%.
    (month,), _ = assess_year(
        [
            realized(AssetClass.STOCK, "300", sale="5000"),
            realized(AssetClass.STOCK, "1000", sale="19000", exercise=True),
        ],
        2026,
    )
    assert month.exempt == Decimal("300")
    assert month.tax_due == Decimal("150")


def test_exercise_is_never_day_trade() -> None:
    day = date(2026, 3, 20)
    ops, _ = classify(
        [
            replace(op(day, "PETR4", Side.BUY, "100", "30"), exercise=True),
            op(day, "PETR4", Side.SELL, "100", "35"),
        ]
    )
    assert {o.trade_type for o in ops} == {TradeType.SWING}
    (sale,) = build_positions(ops).realized
    assert sale.result == Decimal("500")


@pytest.mark.parametrize("ticker", ["IMAB11", "JURO11"])
def test_refused_fund_is_reported_and_the_rest_is_computed(tmp_path: Path, ticker: str) -> None:
    path = tmp_path / "ops.csv"
    path.write_text(
        "data;tipo;ticker;quantidade;preco\n"
        f"2026-01-05;compra;{ticker};10;100,00\n"
        "2026-01-05;compra;PETR4;100;30,00\n",
        encoding="utf-8",
    )
    inputs = load_inputs([path])
    assert [o.ticker for o in inputs.classified()] == ["PETR4"]
    assert [ticker in item for item in inputs.unsupported] == [True]
