"""A note is only used when what was read agrees with the totals printed on it."""

from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.inputs import Inputs, load_inputs
from b3_ir.parsers.note_totals import check_totals
from tests.unit.note_pdf import note_pdf, pdf_page

D = Decimal
BUY = "1 C BOVESPA BBSEGURIDADE ON NM 100 30,00 3.000,00 D"
SELL = "1 V BOVESPA BBSEGURIDADE ON NM 100 31,00 3.100,00 C"
FEES = ("Taxa de liquidação 1,00", "Emolumentos 0,40")


# Buy 3,000 with fees 1.40: trades -3,000.00, net -3,001.40.
@pytest.mark.parametrize(
    "text",
    [
        "Valor líquido das operações 3.000,00 D\nLíquido para 04/03/2026 3.001,40 D",
        "Valor liquido das operacoes: 3.000,00\nLiquido para 04/03/2026 3.001,40",
        "Líquido para 3001,40 D",
        # A note of several pages: the totals are on the last one.
        "Líquido para 04/03/2026 0,00 C\nLíquido para 04/03/2026 3.001,40 D",
    ],
)
def test_matching_totals(text: str) -> None:
    check = check_totals(text, D("-3000"), 1, D("1.40"), D("0"))
    assert (check.fees, check.irrf, check.problem, check.warnings) == (D("1.40"), 0, None, ())


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Valor líquido das operações 30.000,00 D\nLíquido para 30.001,40 D", "Valor líquido"),
        ("Valor líquido das operações 3.000,00 C\nLíquido para 2.998,60 C", "Valor líquido"),
        ("Valor líquido das operações 3.000,00 D\nLíquido para 3.006,30 D", "Líquido para"),
        ("Líquido para 3.001,43 D", "Líquido para"),
    ],
)
def test_mismatch_is_a_problem(text: str, message: str) -> None:
    check = check_totals(text, D("-3000"), 1, D("1.40"), D("0"))
    assert check.problem is not None
    assert message in check.problem


def test_missing_totals_warn() -> None:
    check = check_totals("nada aqui", D("-3000"), 1, D("1.40"), D("0"))
    assert check.problem is None
    assert "não foram conferidos" in check.warnings[0]


def test_labels_unread_by_correpy_count_only_when_the_net_value_proves_them() -> None:
    # 3,000 + 1.40 + 4.90 + 0.25 = 3,006.55.
    fees = "Corretagem 4,90\nISS (SÃO PAULO) 0,25\n"
    proven = check_totals(fees + "Líquido para 3.006,55 D", D("-3000"), 1, D("1.40"), D("0"))
    assert (proven.fees, proven.problem) == (D("6.55"), None)
    # The same labels already inside the fees read: nothing is added.
    included = check_totals(fees + "Líquido para 3.001,40 D", D("-3000"), 1, D("1.40"), D("0"))
    assert (included.fees, included.problem) == (D("1.40"), None)


@pytest.mark.parametrize("net", ["97,60 C", "98,60 C"])
def test_day_trade_irrf_with_or_without_deduction(net: str) -> None:
    # Gain 100, fees 1.40, tax 1.00: net 97.60 when withheld, 98.60 when only stated.
    text = f"IRRF Day Trade: Base R$ 100,00 Projeção R$ 1,00\nLíquido para {net}"
    check = check_totals(text, D("100"), 2, D("1.40"), D("0"))
    assert (check.irrf, check.fees, check.problem) == (D("1.00"), D("1.40"), None)


def test_swing_irrf_stated_but_not_deducted() -> None:
    check = check_totals("Líquido para 3.098,60 C", D("3100"), 1, D("1.40"), D("0.15"))
    assert (check.irrf, check.problem) == (D("0.15"), None)


def _load(tmp_path: Path, content: bytes) -> Inputs:
    pytest.importorskip("correpy")
    path = tmp_path / "xp" / "nota.pdf"
    path.parent.mkdir()
    path.write_bytes(content)
    return load_inputs([path])


def test_pdf_note_is_read_with_its_costs(tmp_path: Path) -> None:
    totals = ("Valor líquido das operações 3.000,00 D", "Líquido para 04/03/2026 3.001,40 D")
    inputs = _load(tmp_path, note_pdf([BUY], [*FEES, *totals]))
    assert inputs.unsupported == []
    assert [(o.ticker, o.quantity, o.unit_price, o.costs) for o in inputs.operations] == [
        ("BBSE3", 100, 30, D("1.40"))
    ]


def test_pdf_brokerage_fee_is_not_lost(tmp_path: Path) -> None:
    summary = [*FEES, "Corretagem 4,90", "Líquido para 04/03/2026 3.006,30 D"]
    inputs = _load(tmp_path, note_pdf([BUY], summary))
    assert [o.costs for o in inputs.operations] == [D("6.30")]


# Each of these used to become a wrong or missing operation without a word.
@pytest.mark.parametrize(
    ("trades", "net"),
    [
        # correpy reads "1000" without separator as 0, "8,005" as 0 and any letter as a sale.
        ([SELL, "1 C BOVESPA BBSEGURIDADE ON NM 1000 30,00 30.000,00 D"], "26.901,40 D"),
        ([SELL, "1 V BOVESPA BBSEGURIDADE ON NM 100 8,005 800,50 C"], "3.899,10 C"),
        (["1 X BOVESPA BBSEGURIDADE ON NM 100 30,00 3.000,00 D"], "3.001,40 D"),
        ([BUY], "3.050,00 D"),
        ([], "0,00 C"),
    ],
)
def test_misread_pdf_note_is_refused_whole(tmp_path: Path, trades: list[str], net: str) -> None:
    inputs = _load(tmp_path, note_pdf(trades, [*FEES, f"Líquido para 04/03/2026 {net}"]))
    assert inputs.operations == []
    assert len(inputs.unsupported) == 1
    assert "nota.pdf" in inputs.unsupported[0]


def test_pdf_without_a_note_is_reported(tmp_path: Path) -> None:
    inputs = _load(tmp_path, pdf_page([(20, 700, "qualquer documento")]))
    assert inputs.operations == []
    assert len(inputs.unsupported) == 1
