"""Sale of subscription rights (specs/008; Solução de Consulta Cosit 166/2021)."""

from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.catalog import load_catalog
from b3_ir.domain.assessment import assess_year
from b3_ir.domain.classify import asset_class_of
from b3_ir.domain.explain import explain
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import AssetClass, Category
from b3_ir.domain.positions import PositionLedger
from b3_ir.errors import UnsupportedOperationError
from b3_ir.inputs import load_inputs
from tests.unit.test_b3_statements import MOVEMENT_HEADER, xlsx
from tests.unit.test_movement_rows import row, typed


def replay(tmp_path: Path, *lines: str) -> PositionLedger:
    inputs = typed(tmp_path, *lines)
    assert inputs.unsupported == []
    return build_ledger(inputs.classified(), inputs.events)


@pytest.mark.parametrize("ticker", ["PETR1", "PETR2", "HGLG12", "ALZR12"])
def test_codes_of_rights(ticker: str) -> None:
    catalog = load_catalog()
    assert asset_class_of(ticker, catalog.asset_classes, catalog.refused)[0] is AssetClass.RIGHT


def test_other_assets_with_the_same_ending() -> None:
    catalog = load_catalog()
    # A preferred share and a fund unit quoted with 12; a right of an infrastructure fund.
    assert asset_class_of("BRGE12", catalog.asset_classes)[0] is AssetClass.STOCK
    assert asset_class_of("ISCJ12", catalog.asset_classes)[0] is AssetClass.FII
    for ticker in ("BODB12", "BCDI12"):  # in the catalog; only its fund is
        with pytest.raises(UnsupportedOperationError, match="FI-Infra"):
            asset_class_of(ticker, catalog.asset_classes, catalog.refused)


def test_right_of_fiagro_is_marked() -> None:
    catalog = load_catalog()
    _, warning = asset_class_of("AGRX12", catalog.asset_classes, catalog.refused)
    assert warning is not None
    assert warning.startswith("UNVERIFIED")


def test_note_name_of_a_right() -> None:
    assert load_catalog().ticker_for_name("FII ALIANZA DIR") == "ALZR12"


def test_received_right_costs_zero_and_pays_15_percent(tmp_path: Path) -> None:
    ledger = replay(tmp_path, "2026-01-20;venda;ALZR12;100;3,00")
    month = assess_year(ledger.realized, 2026)[0][0]
    # 100 x 3.00 = 300; 15% = 45, though the sale is far below R$ 20 mil.
    assert (month.exempt, month.tax_due) == (0, Decimal("45.00"))
    assert "custo zero" in ledger.warnings[0]
    assert ledger.open_positions() == []


def test_bought_right_uses_its_cost(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path, "2026-01-05;compra;ALZR12;100;1,00", "2026-01-20;venda;ALZR12;100;3,00"
    )
    # 100 x (3 - 1) = 200; 15% = 30 (it was 40, at the 20% of the fund unit).
    assert assess_year(ledger.realized, 2026)[0][0].tax_due == Decimal("30.00")
    assert ledger.warnings == []


def test_bought_and_received_rights(tmp_path: Path) -> None:
    sale = "2026-01-20;venda;PETR1;150;3,00"
    ledger = replay(tmp_path, "2026-01-05;compra;PETR1;100;1,00", sale)
    assert ledger.realized[0].result == 350  # 150 x 3 - 100 x 1
    assert "50 direito(s)" in ledger.warnings[0]
    assert "compra a preço 0" in ledger.warnings[0]
    # Received ones typed at zero: average 0.50, so selling 100 gains 100 x 2.50.
    ledger = replay(
        tmp_path,
        "2026-01-05;compra;PETR1;100;1,00",
        "2026-01-06;compra;PETR1;100;0",
        "2026-01-20;venda;PETR1;100;3,00",
    )
    assert ledger.realized[0].result == 250


def test_right_does_not_use_the_limit_of_shares(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        "2026-01-05;compra;PETR4;1000;18,00",
        "2026-01-20;venda;PETR4;1000;19,00",  # sales of 19,000: gain of 1,000 is exempt
        "2026-01-21;venda;PETR2;1000;2,00",  # 2,000 more would cross the limit
    )
    explained = explain(ledger.realized, 2026, 1)
    assert explained.exemption.stock_sales == 19000
    assert explained.assessment.exempt == 1000
    assert explained.assessment.tax_due == Decimal("300.00")
    right = next(t for t in explained.trades if t.ticker == "PETR2")
    assert right.category is Category.RIGHT_SWING
    assert "subscription_right_sale" in [rule.id for rule in right.rules]


def test_losses_are_common_not_of_funds(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        "2026-01-05;compra;BOVA11;100;100,00",
        "2026-01-20;venda;BOVA11;100;97,00",  # common loss of 300
        "2026-02-05;compra;HGLG11;100;160,00",
        "2026-02-20;venda;HGLG11;100;150,00",  # fund loss of 1,000
        "2026-03-20;venda;ALZR12;500;1,00",  # gain of 500: 500 - 300 = 200
    )
    assert assess_year(ledger.realized, 2026)[0][2].tax_due == Decimal("30.00")


def test_day_trade_of_rights(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path, "2026-01-20;compra;ALZR12;100;1,00", "2026-01-20;venda;ALZR12;100;3,00"
    )
    assert assess_year(ledger.realized, 2026)[0][0].tax_due == Decimal("40.00")  # 200 x 20%


def test_unsold_rights_leave_the_portfolio(tmp_path: Path) -> None:
    ledger = replay(tmp_path, "2026-01-05;compra;ALZR12;100;1,00")
    assert ledger.open_positions() == []
    assert "R$ 100,00" in ledger.warnings[0]


BUY_FUND = "2026-01-05;compra;HGLG11;10;160,00"


def cost_and_quantity(ledger: PositionLedger) -> tuple[Decimal, Decimal]:
    (position,) = ledger.open_positions()
    return position.total_cost, position.quantity


def test_exercised_right_adds_its_cost(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-02;compra;HGLG12;5;2,00;1,00",  # 5 x 2 + 1 of fees = 11
        "2026-03-10;subscricao;HGLG11;5;145,00",
        "2026-04-10;venda;HGLG11;15;160,00",
    )
    # Cost 1600 + 725 + 11 = 2336; 15 x 160 = 2400; gain of 64.
    assert ledger.realized[0].result == 64
    (warning,) = ledger.warnings
    assert warning.startswith("UNVERIFIED")
    assert "R$ 11,00 pagos por 5 direito(s) HGLG12" in warning


@pytest.mark.parametrize(
    ("exercised", "cost", "left"),
    [
        (4, 1600 + 4 * 145 + 4 * 2, "6 direito(s) comprado(s) por R$ 12,00"),  # part of 10
        (12, 1600 + 12 * 145 + 20, None),  # all 10 bought and 2 received for free
    ],
)
def test_exercise_of_part_or_more(
    tmp_path: Path, exercised: int, cost: int, left: str | None
) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-02;compra;HGLG12;10;2,00",
        f"2026-03-10;subscricao;HGLG11;{exercised};145,00",
    )
    assert cost_and_quantity(ledger) == (cost, 10 + exercised)
    assert len(ledger.warnings) == (2 if left else 1)
    if left:
        assert left in ledger.warnings[1]


def test_free_rights_typed_at_zero_share_the_cost(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-01;compra;HGLG12;10;0",
        "2026-03-02;compra;HGLG12;10;2,00",
        "2026-03-10;subscricao;HGLG11;5;145,00",
    )
    assert cost_and_quantity(ledger) == (1600 + 725 + 5, 15)  # average right costs 1.00


def test_same_day_purchase_and_exercise(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-10;subscricao;HGLG11;5;145,00",
        "2026-03-10;compra;HGLG12;5;2,00",
    )
    assert cost_and_quantity(ledger) == (1600 + 725 + 10, 15)


def test_later_purchase_is_of_another_offer(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-10;subscricao;HGLG11;5;145,00",
        "2026-08-10;compra;HGLG12;5;2,00",
    )
    assert cost_and_quantity(ledger) == (1600 + 725, 15)


@pytest.mark.parametrize(("day", "expired"), [("2026-05-31", False), ("2026-06-01", True)])
def test_the_cost_of_an_old_offer_is_not_reused(tmp_path: Path, day: str, expired: bool) -> None:
    bought = "2026-03-02;compra;HGLG12;5;2,00"  # 90 and 91 days before
    ledger = replay(tmp_path, bought, f"{day};venda;HGLG12;5;3,00")
    assert ledger.realized[0].result == (15 if expired else 5)
    assert any("venceram" in warning for warning in ledger.warnings) is expired


def test_an_old_right_is_not_exercised(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-01-10;compra;HGLG12;5;2,00",
        "2026-09-10;subscricao;HGLG11;5;145,00",
    )
    assert cost_and_quantity(ledger) == (1600 + 725, 15)
    assert "venceram" in ledger.warnings[0]


@pytest.mark.parametrize(
    ("right", "asset"), [("PETR1", "PETR3"), ("PETR2", "PETR4"), ("KLBN12", "KLBN11")]
)
def test_right_bought_without_having_the_asset(tmp_path: Path, right: str, asset: str) -> None:
    ledger = replay(
        tmp_path, f"2026-03-02;compra;{right};5;2,00", f"2026-03-10;subscricao;{asset};5;30,00"
    )
    assert cost_and_quantity(ledger) == (160, 5)
    assert ledger.open_positions()[0].asset_class is AssetClass.STOCK


def test_asset_sold_out_before_the_exercise(tmp_path: Path) -> None:
    ledger = replay(
        tmp_path,
        BUY_FUND,
        "2026-03-02;venda;HGLG11;10;160,00",
        "2026-03-10;subscricao;HGLG11;5;145,00",
    )
    assert cost_and_quantity(ledger) == (725, 5)


@pytest.mark.parametrize("bought", ["", "2026-03-02;compra;HGLG12;3;2,00"])
def test_subscription_without_history_is_refused(tmp_path: Path, bought: str) -> None:
    sale = "2026-03-05;venda;HGLG12;1;5,00"
    inputs = typed(tmp_path, *filter(None, [bought, sale]), "2026-03-10;subscricao;HGLG11;5;145,00")
    assert "HGLG11 ficou fora do cálculo" in inputs.unsupported[0]
    # The right was sold: its tax does not depend on the history of the fund.
    (sold,) = build_ledger(inputs.classified(), inputs.events).realized
    assert (sold.ticker, sold.unknown_cost) == ("HGLG12", False)
    assert sold.result == (3 if bought else 5)


def test_only_rights_may_be_sold_without_a_purchase(tmp_path: Path) -> None:
    assert typed(tmp_path, "2026-01-20;venda;PETR4;100;30,00").unsupported


@pytest.mark.parametrize(
    ("day", "refused"), [("2026-02-27", 0), ("2026-02-10", 1), ("2026-03-20", 1)]
)
def test_transfer_in_the_statement_needs_its_trade(tmp_path: Path, day: str, refused: int) -> None:
    transfer = row("Debito", "01/03/2026", "Cessão de Direitos", "ALZR12", 4)
    xlsx(tmp_path, [MOVEMENT_HEADER, transfer])
    path = tmp_path / "a.csv"
    path.write_text(f"data;tipo;ticker;quantidade;preco\n{day};venda;ALZR12;4;1,00", "utf-8")
    unsupported = load_inputs([tmp_path]).unsupported
    assert len(unsupported) == refused
    assert all("venda do direito de subscrição ALZR12" in item for item in unsupported)
