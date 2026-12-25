"""Broken or unusual files are reported; nothing disappears from the result in silence."""

import re
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from b3_ir import inputs as inputs_module
from b3_ir.cli import main
from b3_ir.domain.assessment import assess_years, monthly_total
from b3_ir.domain.explain import explain
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import Category
from b3_ir.inputs import Inputs, load_inputs

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf\n"
TRADES = [
    "Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
    "Código de Negociação", "Quantidade", "Preço", "Valor",
]  # fmt: skip


def csv_file(tmp_path: Path, text: str, name: str = "a.csv") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def trade_row(ticker: str, quantity: int, price: float, value: float) -> list[object]:
    return ["05/01/2026", "Compra", "Mercado à Vista", "-", "XP", ticker, quantity, price, value]


def workbook(tmp_path: Path, *sheets: list[list[object]]) -> Path:
    book = Workbook()
    book.remove(book.active)
    for rows in sheets:
        sheet = book.create_sheet()
        for row in rows:
            sheet.append(row)
    path = tmp_path / "extrato.xlsx"
    book.save(path)
    return path


def edit_sheet(path: Path, edit: tuple[str, str]) -> None:
    """Rewrite the XML of the first sheet, to imitate files other programs write."""
    with zipfile.ZipFile(path) as source:
        parts = {name: source.read(name) for name in source.namelist()}
    name = "xl/worksheets/sheet1.xml"
    changed = re.sub(edit[0], edit[1], parts[name].decode(), flags=re.DOTALL)
    assert changed.encode() != parts[name]
    parts[name] = changed.encode()
    with zipfile.ZipFile(path, "w") as target:
        for part, content in parts.items():
            target.writestr(part, content)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (HEADER.replace("custos", "custo"), "colunas desconhecidas: custo"),
        (HEADER.replace("irrf", "custos"), "colunas repetidas: custos"),
        (HEADER.replace("irrf", "") + "2026-01-05;compra;PETR4;1;10;0;5\n", "linha 2"),
        (HEADER + '2026-01-05;compra;"PETR4;1;10;0;0\n2026-01-06;venda;PETR4;1;10;0;0\n', "aspas"),
        (HEADER + "9999-12-31;compra;PETR4;1;10;0;0\n", "linha 2"),
        (HEADER + f"2026-01-05;compra;{'X' * 140_000};1;10;0;0\n", "grande demais"),
    ],
)
def test_csv_problems_are_reported(tmp_path: Path, text: str, message: str) -> None:
    inputs = load_inputs([csv_file(tmp_path, text)])
    assert inputs.operations == []
    assert message in inputs.unsupported[0]


@pytest.mark.parametrize("number", ["9e30", "1_0", "NaN", "1000000000000", "1.000.000.000.000,00"])
def test_absurd_numbers_are_refused(tmp_path: Path, number: str) -> None:
    inputs = load_inputs([csv_file(tmp_path, HEADER + f"2026-01-05;compra;PETR4;{number};1;0;0\n")])
    assert inputs.operations == []
    assert "linha 2: número" in inputs.unsupported[0]


@pytest.mark.parametrize("number", [1e30, 10**13])
def test_absurd_numbers_in_a_statement_are_refused(tmp_path: Path, number: float) -> None:
    rows = [TRADES, trade_row("PETR4", 1, number, 1)]
    inputs = load_inputs([workbook(tmp_path, rows)])
    assert inputs.operations == []
    assert "grande demais" in inputs.unsupported[0]


def test_largest_accepted_numbers_do_not_overflow(tmp_path: Path) -> None:
    big = "999999999999,99"
    rows = f"2026-01-05;compra;PETR4;{big};1;0;0\n2026-02-05;venda;PETR4;{big};{big};0;0\n"
    inputs = load_inputs([csv_file(tmp_path, HEADER + rows)])
    realized = build_ledger(inputs.classified(), inputs.events).realized
    assert assess_years(realized, 2026)[2026][0].darf is not None


def test_csv_accepts_accents_and_empty_trailing_columns(tmp_path: Path) -> None:
    text = "Data;Tipo;Ticker;Quantidade;Preço;;\n2026-01-05;compra;PETR4;1;10;;\n"
    inputs = load_inputs([csv_file(tmp_path, text)])
    assert inputs.unsupported == []
    assert [o.unit_price for o in inputs.operations] == [10]


def test_xlsx_with_a_wrong_stated_size_is_read_whole(tmp_path: Path) -> None:
    rows = [TRADES, trade_row("PETR4", 1, 10, 10), trade_row("VALE3", 1, 10, 10)]
    path = workbook(tmp_path, rows)
    edit_sheet(path, (r'<dimension ref="[^"]*"', '<dimension ref="A1:I2"'))
    assert [o.ticker for o in load_inputs([path]).operations] == ["PETR4", "VALE3"]


def test_truncated_xlsx_does_not_stop_the_others(tmp_path: Path) -> None:
    path = workbook(tmp_path, [TRADES, trade_row("PETR4", 1, 10, 10)])
    edit_sheet(path, (r"</sheetData>.*", ""))
    other = csv_file(tmp_path, HEADER + "2026-01-05;compra;VALE3;1;10;0;0\n")
    inputs = load_inputs([path, other])
    assert [o.ticker for o in inputs.operations] == ["VALE3"]
    assert "planilha inválida" in inputs.unsupported[0]


def test_xlsx_with_data_in_a_second_sheet_is_refused(tmp_path: Path) -> None:
    rows = [TRADES, trade_row("PETR4", 1, 10, 10)]
    inputs = load_inputs([workbook(tmp_path, rows, rows)])
    assert inputs.operations == []
    assert "mais de uma aba" in inputs.unsupported[0]
    assert load_inputs([workbook(tmp_path, rows, [])]).unsupported == []


def test_xlsx_value_that_disagrees_warns(tmp_path: Path) -> None:
    # 3 x 10.33 = 30.99 is within half a cent a share of 31.00; 100 x 10 is not 100.
    rows = [TRADES, trade_row("PETR4", 3, 10.33, 31), trade_row("VALE3", 100, 10, 100)]
    warnings = [w for w in load_inputs([workbook(tmp_path, rows)]).warnings if "confira" in w]
    assert len(warnings) == 1
    assert "VALE3" in warnings[0]


def test_unexpected_error_in_one_file_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(path: Path) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(inputs_module, "parse_operations_csv", broken)
    inputs = load_inputs([csv_file(tmp_path, HEADER)])
    assert inputs.unsupported == ["a.csv: não foi possível ler o arquivo (RuntimeError: boom)"]


def test_half_cent_after_a_repeating_average_price(tmp_path: Path) -> None:
    # Average (16 x 39.60 + 2 x 24.45) / 18 = 37.91666...; gain 5 x 76.67 - 189.58333... =
    # 193.7666...; 15% = 29.065 exactly, which rounds half up to 29.07.
    rows = (
        "2026-01-05;compra;BOVA11;16;39,60;0;0\n2026-01-06;compra;BOVA11;2;24,45;0;0\n"
        "2026-02-05;venda;BOVA11;5;76,67;0;0\n"
    )
    inputs = load_inputs([csv_file(tmp_path, HEADER + rows)])
    realized = build_ledger(inputs.classified(), inputs.events).realized
    february = assess_years(realized, 2026)[2026][0]
    assert february.darf is not None
    assert february.darf.amount == Decimal("29.07")
    payment = explain(realized, 2026, 2).payment
    assert (payment.total, payment.payable) == (Decimal("29.065"), Decimal("29.07"))
    assert monthly_total(Decimal("29.0649"), Decimal(0)) == Decimal("29.0649")


# PETR4: sale without the purchase. VALE3: 30,000 bought, sold for 31,000.
MISSING_PURCHASE = (
    HEADER + "2026-01-05;compra;VALE3;1000;30;0;0\n2026-02-05;venda;VALE3;600;31;0;0\n"
    "2026-02-06;venda;PETR4;100;{price};0;0,50\n"
)


def _broken(tmp_path: Path, text: str) -> Inputs:
    return load_inputs([csv_file(tmp_path, text)])


def test_sale_without_purchase_keeps_the_other_assets(tmp_path: Path) -> None:
    inputs = _broken(tmp_path, MISSING_PURCHASE.format(price="10"))
    assert len(inputs.unsupported) == 1
    assert "PETR4" in inputs.unsupported[0]
    assert "VALE3" not in inputs.unsupported[0]
    ledger = build_ledger(inputs.classified(), inputs.events)
    month = assess_years(ledger.realized, 2026)[2026][0]
    # 600 x (31 - 30) = 600; sales 18,600 + 1,000 = 19,600: still exempt.
    assert month.results[Category.STOCK_SWING] == 600
    assert month.exempt == 600
    assert month.irrf_used == 0
    assert "PETR4 (R$ 1000,00)" in month.warnings[0]
    assert list(ledger.positions) == ["VALE3"]


def test_sale_without_purchase_counts_for_the_exemption_limit(tmp_path: Path) -> None:
    # 18,600 + 2,000 = 20,600 > 20,000: the 600 of VALE3 are taxed, 15% = 90.
    inputs = _broken(tmp_path, MISSING_PURCHASE.format(price="20"))
    ledger = build_ledger(inputs.classified(), inputs.events)
    month = assess_years(ledger.realized, 2026)[2026][0]
    assert month.exempt == 0
    assert month.darf is not None
    assert month.darf.amount == 90


def test_day_trade_of_an_unbalanced_ticker_is_still_taxed(tmp_path: Path) -> None:
    rows = (
        "2026-02-05;venda;PETR4;100;10;0;0\n"
        "2026-02-06;compra;PETR4;100;10;0;0\n2026-02-06;venda;PETR4;100;12;0;0\n"
    )
    inputs = _broken(tmp_path, HEADER + rows)
    month = assess_years(build_ledger(inputs.classified(), []).realized, 2026)[2026][0]
    assert month.results[Category.STOCK_DAY] == 200


def test_tickers_linked_to_an_unbalanced_one_go_with_it(tmp_path: Path) -> None:
    text = (
        "data;tipo;ticker;quantidade;preco;novo_ticker\n"
        "2026-01-05;compra;BBSE3;10;10;\n2026-01-06;venda;BBSE3;50;10;\n"
        "2026-01-07;compra;PETR4;10;10;\n2026-01-08;troca_ticker;PETR4;10;;VALE3\n"
        "2026-01-09;venda;VALE3;50;10;\n2026-01-05;compra;ITUB4;10;10;\n"
    )
    inputs = _broken(tmp_path, text)
    marked = {o.ticker for o in inputs.operations if o.unknown_cost}
    assert marked == {"BBSE3", "PETR4", "VALE3"}
    assert len(inputs.unsupported) == 2
    assert inputs.events == []


def test_commands_run_with_a_sale_without_purchase(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = str(csv_file(tmp_path, MISSING_PURCHASE.format(price="10")))
    package = str(tmp_path / "p.zip")
    year = ["--ano", "2026"]
    for command in (
        ["mensal", path],
        ["anual", path, *year],
        ["explicar", "2026-02", path],
        ["posicoes", path],
        ["conferir", path, *year],
        ["declaracao", path, *year],
    ):
        code = main(command)
        output = capsys.readouterr()
        assert code == 3, (command, output.out, output.err)
        assert "PETR4" in output.out + output.err
    assert main(["pacote", path, *year, "--saida", package]) == 3
    with zipfile.ZipFile(package) as archive:
        report = "".join(archive.read(n).decode("utf-8", "ignore") for n in archive.namelist())
    assert "PETR4" in report


@pytest.mark.parametrize("price", ["1.000", "9e30", "abc"])
def test_simulation_refuses_ambiguous_or_absurd_prices(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], price: str
) -> None:
    path = str(csv_file(tmp_path, HEADER + "2026-01-05;compra;PETR4;10;10;0;0\n"))
    assert main(["simular", path, "--vender", f"PETR4:10:{price}"]) == 1
    assert "preço inválido" in capsys.readouterr().err
