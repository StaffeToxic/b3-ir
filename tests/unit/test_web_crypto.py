"""Crypto files on the page (specs/012)."""

from datetime import date
from pathlib import Path

import pytest

from b3_ir.web.analysis import analyze_files
from b3_ir.web.own_files import OwnFile, own_file

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
CRYPTO = (EXAMPLES / "criptoativos.csv").read_bytes()
STOCKS = (EXAMPLES / "operacoes.csv").read_bytes()
TODAY = date(2026, 12, 26)


def test_example_by_hand() -> None:
    # Cost: 100,200 / 0.5 = 200,400 per BTC.
    # March: 24,000 <= 35,000, exempt gain of 24,000 - 50 - 20,040 = 3,910.
    # June: 60,000 - 100 - 40,080 = 19,820 x 15% = 2,973.00.
    # August: swap for 15,000 <= 35,000, exempt; ETH costs 15,000.
    # Left: 0.15 BTC = 30,060.
    year = analyze_files([("criptoativos.csv", CRYPTO)], TODAY)["cripto"]["2026"]
    march, june, august = year["months"]
    assert (march["exempt"], march["darf"]) == ("3910.00", None)
    assert june["darf"]["amount"] == "2973.00"
    assert (june["darf"]["code"], june["darf"]["due_date"]) == ("1897", "2026-07-31")
    assert august["darf"] is None
    assert {h["asset"]: float(h["total_cost"]) for h in year["holdings"]} == {
        "BTC": 30060,
        "ETH": 15000,
    }


def test_the_exchange_result_does_not_change() -> None:
    alone = analyze_files([("operacoes.csv", STOCKS)], TODAY)
    both = analyze_files([("operacoes.csv", STOCKS), ("criptoativos.csv", CRYPTO)], TODAY)
    assert both.pop("cripto")
    assert alone.pop("cripto") == {}
    assert both == alone


def test_only_crypto_has_its_years_and_no_error() -> None:
    result = analyze_files([("a/criptoativos.csv", CRYPTO)], TODAY)
    assert result["anos"] == [2026]
    assert result["nao_suportados"] == []
    assert result["mensal"] == {"2026": []}


def test_refusals_reach_the_page() -> None:
    header, first, *_ = CRYPTO.decode().splitlines()
    oversold = f"{header}\n{first}\n2026-02-01;venda;BTC;9;10;0;brasil;;\n".encode()
    (message,) = analyze_files([("x/c.csv", oversold)], TODAY)["nao_suportados"]
    assert message.startswith("c.csv: ")
    abroad = f"{header}\n{first.replace('brasil', 'exterior')}\n".encode()
    (message,) = analyze_files([("c.csv", abroad)], TODAY)["nao_suportados"]
    assert "exterior" in message
    (message,) = analyze_files([("a.csv", CRYPTO), ("b.csv", CRYPTO)], TODAY)["nao_suportados"]
    assert "um arquivo só" in message


def test_kept_without_sales_is_in_every_finished_year() -> None:
    header = CRYPTO.decode().splitlines()[0]
    old = f"{header}\n2021-05-10;compra;BTC;0,1;30000;0;propria;;\n".encode()
    result = analyze_files([("c.csv", old)], TODAY)
    assert result["anos"] == [2024, 2025]
    assert result["cripto"]["2025"]["holdings"][0]["total_cost"] == "30000"


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("c.csv", CRYPTO, True),
        ("C.CSV", b"\xef\xbb\xbf" + CRYPTO, True),
        ("o.csv", STOCKS, False),
        ("c.xlsx", CRYPTO, False),
        ("vazio.csv", b"", False),
    ],
)
def test_told_apart_by_the_header(name: str, content: bytes, expected: bool) -> None:
    assert (own_file(name, content) is OwnFile.CRYPTO) is expected
