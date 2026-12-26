"""The amounts, fields and rates of the guides on the site come from b3-ir (specs/010)."""

import re
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir import rules
from b3_ir.domain.late_payment import late_payment
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from tests.unit.test_browser_build import build

ROOT = Path(__file__).resolve().parents[2]
GUIDES = {name: re.sub(r"<[^>]+>", "", body) for name, (_, _, body) in build.guide_texts().items()}
TODAY = date(2026, 12, 26)
SELIC = {f"2026-{month:02d}": Decimal(1) for month in range(1, 13)}  # the fine ignores it
ARROW = "\u203a"


def tax(tmp_path: Path, month: str, *rows: str) -> Decimal:
    path = tmp_path / "ops.csv"
    path.write_text("\n".join(("data;tipo;ticker;quantidade;preco", *rows)), encoding="utf-8")
    result = Overview.build(load_inputs([path]), TODAY)
    assert not result.inputs.unsupported
    (found,) = [m for m in result.year(2026).report.monthly_table if m.month == month]
    return found.tax_due


@pytest.mark.parametrize(
    ("sold", "cost", "expected"), [(18000, 15000, 0), (20000, 17000, 0), (22000, 19000, 450)]
)
def test_limit_of_20_thousand(tmp_path: Path, sold: int, cost: int, expected: int) -> None:
    rows = (
        f"2026-01-05;compra;ITSA4;1000;{cost // 1000}",
        f"2026-02-10;venda;ITSA4;1000;{sold // 1000}",
    )
    assert tax(tmp_path, "2026-02", *rows) == expected
    line = f"R$ {sold // 1000}.000R$ {cost // 1000}.000R$ 3.000" + (
        f"R$ {expected}" if expected else "Isento"
    )
    assert line in GUIDES["vendi-menos-de-20-mil"]


def test_fund_sale(tmp_path: Path) -> None:
    rows = ("2026-01-05;compra;HGLG11;10;100", "2026-02-10;venda;HGLG11;10;120")
    assert tax(tmp_path, "2026-02", *rows) == 40
    assert "R$ 1.000 e foram vendidas por R$ 1.200 pagam R$ 40" in GUIDES["como-declarar-fii"]


def test_loss_used_later(tmp_path: Path) -> None:
    rows = (
        "2026-02-05;compra;ITSA4;1000;10",
        "2026-03-10;venda;ITSA4;1000;9",
        "2026-04-06;compra;BOVA11;100;100",
        "2026-05-11;venda;BOVA11;100;130",
    )
    assert tax(tmp_path, "2026-05", *rows) == 300
    assert "15% sobre R$ 2.000: R$ 300, e não R$ 450" in GUIDES["prejuizo-na-bolsa"]


def test_average_cost(tmp_path: Path) -> None:
    path = tmp_path / "ops.csv"
    rows = ("2026-01-05;compra;ITSA4;100;10", "2026-01-06;compra;ITSA4;100;14")
    content = ("data;tipo;ticker;quantidade;preco", *rows, "2026-02-10;venda;ITSA4;50;20")
    path.write_text("\n".join(content), encoding="utf-8")
    (asset,) = Overview.build(load_inputs([path]), TODAY).year(2026).report.assets
    assert (asset.quantity, asset.cost) == (150, 1800)
    assert "restam 150 ações com custo de R$ 1.800" in GUIDES["como-declarar-acoes"]


@pytest.mark.parametrize(("days", "fine"), [(10, 33), (60, 198), (61, 200), (90, 200)])
def test_fine(days: int, fine: int) -> None:
    due = date(2026, 6, 30)
    paid = date.fromordinal(due.toordinal() + days)
    assert late_payment(Decimal(1000), due, paid, SELIC).fine == fine


def test_every_field_named_is_a_confirmed_one() -> None:
    fields = tomllib.loads((ROOT / "src/b3_ir/data/dirpf/2026.toml").read_text(encoding="utf-8"))
    known = {
        f" {ARROW} ".join(field["caminho"])
        for field in fields["campos"].values()
        if field["status"] == "VERIFIED"
    }
    for name, text in GUIDES.items():
        for path in re.findall(rf"(?:Patrimônio|Rendimentos) {ARROW}[^.\n]*", text):
            assert any(path.startswith(field) for field in known), (name, path)


def test_every_guide_links_official_sources() -> None:
    for name, page in build.guide_pages().items():
        assert "__" not in page
        links = re.findall(r'href="(https?://[^"/]+)', page.partition("<h2>Fontes</h2>")[2])
        assert links, name
        assert all(link.endswith(".gov.br") for link in links), (name, links)
        assert "<script" not in page


def test_rates_in_the_texts_are_the_current_ones() -> None:
    def percent(rule: str) -> str:
        value, _ = rules.decimal_rule(rule, TODAY)
        return f"{(value * 100).normalize():f}%".replace(".", ",")

    assert f"FII e Fiagro: {percent('fii_rate')}" in GUIDES["vendi-menos-de-20-mil"]
    assert f"Day trade: {percent('day_trade_rate')}" in GUIDES["vendi-menos-de-20-mil"]
    assert f"{percent('jcp_withholding_rate')} desde 2026" in GUIDES["dividendos-e-jcp"]
    assert f"retém {percent('dividend_withholding_rate')}" in GUIDES["dividendos-e-jcp"]
