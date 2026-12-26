"""Investments abroad on the page (specs/011)."""

from datetime import date
from pathlib import Path

import pytest

from b3_ir.web.analysis import analyze_files
from b3_ir.web.own_files import OwnFile, own_file

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
FOREIGN = (EXAMPLES / "exterior.csv").read_bytes()
STOCKS = (EXAMPLES / "operacoes.csv").read_bytes()
CRYPTO = (EXAMPLES / "criptoativos.csv").read_bytes()
TODAY = date(2026, 12, 26)


def test_example_by_hand() -> None:
    # Selling rates of the Banco Central: 5.7808 (purchase), 5.6328 (dividend), 5.4828 (money of
    # the sale), 5.3186 (interest). Buying rate of the foreign tax: 5.6322.
    # AAPL: 1,040 x 5.4828 = 5,702.112; cost of 4 = 920 x 5.7808 = 5,318.336; gain 383.776.
    # Dividend 2.60 x 5.6328 = 14.64528. AAPL adds up to 398.42.
    # Interest 12 x 5.3186 = 63.82. Year: 462.24 x 15% = 69.34.
    # Tax abroad 0.78 x 5.6322 = 4.39, limited to 15% of 14.64528 = 2.20. Due: 67.14.
    year = analyze_files([("exterior.csv", FOREIGN)], TODAY)["exterior"]["2025"]
    assert (year["result"], year["tax"]) == ("462.24", "69.34")
    assert (year["foreign_tax_credit"], year["tax_due"]) == ("2.20", "67.14")
    # Six shares left: 1,380 x 5.7808 = 7,977.504.
    assert {a["asset"]: a["cost"] for a in year["assets"]}["AAPL"] == "7977.50"


def test_the_other_results_do_not_change() -> None:
    others = [("operacoes.csv", STOCKS), ("criptoativos.csv", CRYPTO)]
    alone = analyze_files(others, TODAY)
    both = analyze_files([*others, ("exterior.csv", FOREIGN)], TODAY)
    assert both.pop("exterior")
    assert alone.pop("exterior") == {}
    assert both.pop("anos") == [2025, *alone.pop("anos")]
    assert both.keys() == alone.keys()
    assert all(both["mensal"][year] == months for year, months in alone["mensal"].items())
    assert both["cripto"] == alone["cripto"]


def test_only_foreign_has_its_years_and_no_error() -> None:
    result = analyze_files([("a/exterior.csv", FOREIGN)], TODAY)
    assert result["anos"] == [2025]
    assert result["nao_suportados"] == []


def test_refusals_reach_the_page() -> None:
    header, *_ = FOREIGN.decode().splitlines()
    oversold = f"{header}\n2025-02-10;venda;AAPL;1;230,00;;USD;;;;;;;\n".encode()
    (message,) = analyze_files([("x/e.csv", oversold)], TODAY)["nao_suportados"]
    assert "exterior em 2025" in message
    assert "saldo_inicial" in message
    broken = f"{header}\n2025-02-10;nada;AAPL;1;230,00;;USD;;;;;;;\n".encode()
    (message,) = analyze_files([("e.csv", broken)], TODAY)["nao_suportados"]
    assert "tipo desconhecido" in message
    (message,) = analyze_files([("a.csv", FOREIGN), ("b.csv", FOREIGN)], TODAY)["nao_suportados"]
    assert "envie só um" in message


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("exterior.csv", FOREIGN, OwnFile.FOREIGN),
        ("criptoativos.csv", CRYPTO, OwnFile.CRYPTO),
        ("operacoes.csv", STOCKS, None),
        ("exterior.pdf", FOREIGN, None),
        ("vazio.csv", b"", None),
    ],
)
def test_kind_of_file(name: str, content: bytes, expected: OwnFile | None) -> None:
    assert own_file(name, content) is expected
