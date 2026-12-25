"""Year panel, declaration guide, DARF states and checklist (spec 004).

Hand values for examples/operacoes.csv are in tests/golden/test_example_year.py.
"""

import csv
import io
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_INCOMPLETE, EXIT_OK, main
from b3_ir.domain.checklist import CheckLevel
from b3_ir.domain.darfs import DarfState, darf_statuses
from b3_ir.domain.models import Darf, DarfPayment
from b3_ir.errors import ParseError
from b3_ir.filing_map import load_filing_map
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.parsers.csv_ops import parse_operations_csv
from b3_ir.report.html_report import report_page
from b3_ir.report.package import build_package

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "operacoes.csv"
HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf\n"
TODAY = date(2027, 1, 15)
D = Decimal


def overview(tmp_path: Path, rows: str, today: date = TODAY, example: bool = False) -> Overview:
    path = tmp_path / "linhas.csv"
    path.write_text(HEADER + rows, encoding="utf-8")
    return Overview.build(load_inputs([EXAMPLE, path] if example else [path]), today)


def amounts(view: object, entry_id: str) -> dict[str, Decimal | None]:
    entries = {e.id: e for e in view.guide.entries}  # type: ignore[attr-defined]
    return {v.label: v.amount for v in entries[entry_id].values}


# --- panel ---------------------------------------------------------------------------


def test_panel_of_the_example(tmp_path: Path) -> None:
    panel = overview(tmp_path, "", example=True).year(2026).panel
    assert [m.month[-2:] for m in panel.months] == [f"{n:02d}" for n in range(1, 13)]
    feb, mar, apr, may, jun = panel.months[1:6]
    assert (feb.results["comum"], feb.exempt, feb.stock_sales) == (D(0), D(796), D(4800))
    assert feb.exemption_limit == D(20000)
    assert (feb.irrf_common, feb.irrf_day_trade) == (D("0.24"), D(0))
    assert (mar.results["comum"], mar.losses["comum"]) == (D(-4020), D(4020))
    # A month without sales keeps the balance of the one before.
    assert (apr.losses["comum"], apr.exemption_limit) == (D(4020), None)
    assert (may.results["day_trade"], may.irrf_day_trade) == (D(490), D("3.15"))
    # Before the offset: 994 is what the form asks for, not zero.
    assert (jun.results["comum"], jun.losses["comum"]) == (D(994), D(3026))
    assert panel.months[-1].losses["comum"] == D(3026)


def test_panel_carries_losses_across_years(tmp_path: Path) -> None:
    # Loss of 100 x (10 - 8) = 200 in 2025.
    rows = "2025-03-03;compra;BOVA11;100;10;0;0\n2025-04-01;venda;BOVA11;100;8;0;0\n"
    rows += "2026-02-02;compra;ITSA4;10;10;0;0\n"
    view = overview(tmp_path, rows).year(2026)
    assert view.panel.opening_losses["comum"] == D(200)
    assert amounts(view, "prejuizo-anterior")["Operações Comuns"] == D(200)


def test_stated_loss_shows_only_from_its_month_on(tmp_path: Path) -> None:
    rows = "2026-03-31;prejuizo_anterior;FII;;50;;\n2026-05-04;compra;ITSA4;10;10;0;0\n"
    panel = overview(tmp_path, rows).year(2026).panel
    assert panel.opening_losses["fii"] == D(0)
    assert [m.losses["fii"] for m in panel.months[1:4]] == [D(0), D(50), D(50)]


# --- guide ---------------------------------------------------------------------------


def test_guide_values_of_the_example(tmp_path: Path) -> None:
    view = overview(tmp_path, "", example=True).year(2026)
    itsa = next(e for e in view.guide.entries if e.id == "bem-ITSA4")
    assert itsa.description == "60 ações ITSA4, custo médio de R$ 9,55"
    assert [v.amount for v in itsa.values] == [D("0.00"), D("573.00")]
    assert itsa.optional  # below R$ 1,000
    assert amounts(view, "ganhos-isentos") == {"Ganhos do ano": D("3463.00")}
    assert amounts(view, "bonificacao-ITSA4") == {"Valor recebido no ano": D("300.00")}
    assert amounts(view, "mes-2026-03")["Operações Comuns"] == D("-4020.00")
    may = amounts(view, "mes-2026-05")
    assert may["Operações Day-Trade"] == D("490.00")
    assert may["Imposto pago - DARF 6015"] is None  # due, and no payment stated


def test_paid_tax_goes_without_fine_and_interest(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-08-10;darf_pago;2026-05;;91,81;14,46;\n", example=True).year(
        2026
    )
    assert amounts(view, "mes-2026-05")["Imposto pago - DARF 6015"] == D("91.81")


def test_minimum_is_per_company(tmp_path: Path) -> None:
    # 600 of PETR3 and 600 of PETR4 are 1,200 of one company; 999 of ITSA4 is below.
    rows = (
        "2026-01-05;compra;PETR3;60;10;0;0\n2026-01-05;compra;PETR4;60;10;0;0\n"
        "2026-01-05;compra;ITSA4;999;1;0;0\n"
    )
    entries = overview(tmp_path, rows).year(2026).guide.entries
    assert {e.title: e.optional for e in entries} == {"ITSA4": True, "PETR3": False, "PETR4": False}


@pytest.mark.parametrize(("price", "optional"), [("140", True), ("140,01", False)])
def test_fund_minimum_is_exclusive(tmp_path: Path, price: str, optional: bool) -> None:
    rows = f"2026-01-05;compra;HGLG11;1;{price};0;0\n"
    entry = overview(tmp_path, rows).year(2026).guide.entries[0]
    assert entry.optional is optional


def test_unknown_previous_year_is_blank_not_zero(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-06-30;saldo_inicial;PETR4;100;30;;\n").year(2026)
    assert amounts(view, "bem-PETR4") == {
        "Situação em 31/12/2025": None,
        "Situação em 31/12/2026": D("3000.00"),
    }
    first = view.checks[0]
    assert first.level is CheckLevel.ERROR
    assert "PETR4" in first.details[0]


def test_holding_without_trades_has_its_own_year(tmp_path: Path) -> None:
    view = overview(tmp_path, "2024-05-06;compra;PETR4;100;30;0;0\n")
    assert view.years == [2024, 2025, 2026]
    assert amounts(view.year(2026), "bem-PETR4")["Situação em 31/12/2026"] == D("3000.00")


def test_filing_map_is_sourced_and_has_no_codes() -> None:
    names = load_filing_map(2026)
    for key, field in names.fields.items():
        assert field.source.startswith("https://www.gov.br/receitafederal/"), key
        assert field.checked_on <= date.today(), key  # noqa: DTZ011
        assert field.verified or field.doubt, key
        assert not any(char.isdigit() for char in "".join(field.path)), key


def test_future_exercise_uses_the_last_names_and_says_so(tmp_path: Path) -> None:
    guide = overview(tmp_path, "", example=True).year(2026).guide
    assert (guide.exercise, guide.names_from) == (2027, 2026)
    assert "2027" in guide.notice
    assert load_filing_map(2020).exercise == 2026


# --- DARFs ---------------------------------------------------------------------------

DARF = Darf("6015", "2026-05", date(2026, 6, 30), D("100.00"))
SELIC = {"2026-07": D("0.01")}


def payment(
    day: date, principal: str, additions: str = "0", period: str = "2026-05"
) -> DarfPayment:
    return DarfPayment(day, period, D(principal), D(additions), "teste")


def test_darf_states() -> None:
    on_time = payment(date(2026, 6, 30), "100")
    paid, _ = darf_statuses([DARF], [on_time], date(2026, 8, 3), SELIC)
    assert (paid[0].state, paid[0].remaining, paid[0].notes) == (DarfState.PAID, D(0), ())
    due, _ = darf_statuses([DARF], [], date(2026, 6, 30), SELIC)
    assert (due[0].state, due[0].late) == (DarfState.DUE, None)


def test_overdue_darf_has_fine_and_interest() -> None:
    # 34 days x 0.33% = 11.22%; Selic of July 1% + 1% of August = 2%.
    overdue, _ = darf_statuses([DARF], [], date(2026, 8, 3), SELIC)
    late = overdue[0].late
    assert overdue[0].state is DarfState.OVERDUE
    assert late is not None
    assert (late.fine, late.interest, late.total) == (D("11.22"), D("2.00"), D("113.22"))


def test_partial_payment_leaves_the_rest_overdue() -> None:
    statuses, _ = darf_statuses([DARF], [payment(date(2026, 6, 1), "40")], date(2026, 8, 3), SELIC)
    assert (statuses[0].state, statuses[0].remaining) == (DarfState.OVERDUE, D(60))
    assert "faltam R$ 60,00" in statuses[0].notes[0]


def test_late_payment_without_additions_is_noted() -> None:
    late = payment(date(2026, 8, 3), "100", "5")
    statuses, _ = darf_statuses([DARF], [late], date(2026, 8, 3), SELIC)
    assert statuses[0].state is DarfState.PAID
    assert "o cálculo dá R$ 13,22" in statuses[0].notes[0]


def test_overpaid_and_unmatched_payments_are_noted() -> None:
    payments = [payment(date(2026, 6, 1), "130"), payment(date(2026, 6, 1), "9", period="2026-04")]
    statuses, warnings = darf_statuses([DARF], payments, date(2026, 6, 2), SELIC)
    assert "R$ 30,00 a mais" in statuses[0].notes[0]
    assert "2026-04" in warnings[0]


def test_missing_selic_does_not_hide_the_darf() -> None:
    statuses, _ = darf_statuses([DARF], [], date(2026, 9, 3), SELIC)
    assert statuses[0].late is None
    assert "Selic" in statuses[0].notes[0]


@pytest.mark.parametrize(
    "row",
    [
        "2026-06-30;darf_pago;2026-13;;91,81;0;",
        "2026-06-30;darf_pago;PETR4;;91,81;0;",
        "2026-04-30;darf_pago;2026-05;;91,81;0;",
        "2026-06-30;darf_pago;2026-05;;0;0;",
        "2026-06-30;darf_pago;2026-05;1;91,81;0;",
    ],
)
def test_bad_payment_rows_are_refused(tmp_path: Path, row: str) -> None:
    path = tmp_path / "x.csv"
    path.write_text(HEADER + row + "\n", encoding="utf-8")
    with pytest.raises(ParseError, match="linha 2"):
        parse_operations_csv(path)


def test_payment_file_sent_twice_counts_once(tmp_path: Path) -> None:
    text = HEADER + "2026-06-30;darf_pago;2026-05;;91,81;0;\n"
    for name in ("a.csv", "b.csv"):
        (tmp_path / name).write_text(text, encoding="utf-8")
    inputs = load_inputs([tmp_path])
    assert len(inputs.payments) == 1
    assert inputs.warnings == []


# --- checklist -----------------------------------------------------------------------


def levels(view: object) -> dict[str, CheckLevel]:
    return {c.title: c.level for c in view.checks}  # type: ignore[attr-defined]


def test_checklist_puts_problems_first(tmp_path: Path) -> None:
    view = overview(tmp_path, "", example=True).year(2026)
    found = levels(view)
    assert next(iter(found)) == "DARFs vencidos sem pagamento informado"
    assert found["Ano encerrado"] is CheckLevel.OK
    assert found["Todos os negócios têm custos"] is CheckLevel.OK
    running = overview(tmp_path, "", date(2026, 12, 25), example=True).year(2026)
    assert levels(running)["O ano ainda não terminou"] is CheckLevel.ATTENTION


def test_checklist_reports_trades_without_costs_and_unconfirmed_fields(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-01-05;compra;BOVA11;10;120;0;0\n").year(2026)
    found = {c.title: c.details for c in view.checks}
    assert "BOVA11 (1)" in found["Negócios sem custos da corretora"][0]
    assert "BOVA11" in found["Campos da declaração a confirmar"][0]


def test_checklist_explains_the_rounding_doubt(tmp_path: Path) -> None:
    # 100 x (10.01 - 9) - 0.33 = 100.67; 15% = 15.1005, not a whole cent.
    rows = "2026-01-05;compra;BOVA11;100;9;0;0\n2026-02-05;venda;BOVA11;100;10,01;0,33;0\n"
    found = {c.title: c.details for c in overview(tmp_path, rows).year(2026).checks}
    assert "último centavo" in found["Regras sem confirmação oficial"][0]


# --- package and commands ------------------------------------------------------------


def test_package_contents(tmp_path: Path) -> None:
    source = overview(tmp_path, "2026-06-30;darf_pago;2026-05;;91,81;0;\n", example=True)
    with zipfile.ZipFile(io.BytesIO(build_package(source, 2026))) as archive:
        assert archive.testzip() is None
        names = {name.rpartition("/")[2] for name in archive.namelist()}
        readme = archive.read("b3-ir_2026/LEIA-ME.txt").decode("utf-8-sig")
        assert all(name in readme for name in names - {"LEIA-ME.txt"})
        text = archive.read("b3-ir_2026/vendas.csv").decode("utf-8-sig")
        sales = list(csv.DictReader(text.splitlines(), delimiter=";"))
        assert [s["resultado"] for s in sales if s["ticker"] == "PETR4"] == ["-4020,00", "490,00"]
        darfs = archive.read("b3-ir_2026/darfs.csv").decode("utf-8-sig")
        assert "2026-05;6015;30/06/2026;91,81;91,81;0,00;Pago;30/06/2026;0,00" in darfs


def test_report_escapes_text_from_files(tmp_path: Path) -> None:
    source = overview(tmp_path, "", example=True)
    source.inputs.warnings.append("<script>alert(1)</script>")
    page = report_page(source, source.year(2026))
    assert "<script" not in page
    assert "&lt;script&gt;" in page


def test_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = ["--sem-aviso"]
    assert main([*base, "declaracao", str(EXAMPLE), "--ano", "2026"]) == EXIT_INCOMPLETE
    out = capsys.readouterr().out
    assert "Situação em 31/12/2026: R$ 573,00" in out
    assert "ANTES DE DECLARAR" in out
    paid = tmp_path / "pago.csv"
    paid.write_text(HEADER + "2026-06-30;darf_pago;2026-05;;91,81;0;\n", encoding="utf-8")
    assert main([*base, "conferir", str(EXAMPLE), str(paid), "--ano", "2026"]) == EXIT_OK
    assert "[Certo] Nenhum DARF vencido" in capsys.readouterr().out
    target = tmp_path / "novo" / "pacote.zip"
    command = [*base, "pacote", str(EXAMPLE), str(paid), "--ano", "2026", "--saida", str(target)]
    assert main(command) == EXIT_OK
    assert zipfile.is_zipfile(target)
    assert main(command) == EXIT_ERROR  # never overwrites
    assert main([*base, "conferir", str(EXAMPLE), "--ano", "2019"]) == EXIT_ERROR
