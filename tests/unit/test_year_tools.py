"""The file that takes one year to the next, and the calendar of the DARFs (specs/009)."""

import random
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_OK, main
from b3_ir.domain.closing import YearClosing
from b3_ir.domain.darfs import DarfState, DarfStatus
from b3_ir.domain.models import Darf
from b3_ir.errors import UnsupportedOperationError
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.report.calendar import darf_calendar
from b3_ir.report.csv_out import closing_csv
from b3_ir.web.analysis import analyze_files
from tests.unit.test_b3_statements import MOVEMENT_HEADER, xlsx

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;corretora;novo_ticker"
TODAY = date(2027, 2, 1)


def overview(tmp_path: Path, name: str, content: str, *others: Path) -> Overview:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return Overview.build(load_inputs([path, *others]), TODAY)


def rows(*lines: str) -> str:
    return "\n".join((HEADER, *lines)) + "\n"


def values(closing: YearClosing) -> list[tuple[str, str, Decimal | None, Decimal]]:
    return [(row.kind, row.ticker, row.quantity, row.price) for row in closing.rows]


def test_closing_by_hand(tmp_path: Path) -> None:
    # ITSA4: 100 @ 10 + 5 of costs = 1,005 -> 10.05 each; 40 left.
    # Loss: 60 x (9 - 10.05) = -63.
    # BOVA11: 10 x (105 - 100) = 50, less the loss of 63: loss of 13 left.
    closed = overview(
        tmp_path,
        "ops.csv",
        rows(
            "2025-03-03;compra;ITSA4;100;10,00;5,00;;;",
            "2025-04-01;venda;ITSA4;60;9,00;;;;",
            "2025-05-02;compra;BOVA11;10;100,00;;;;",
            "2025-06-02;venda;BOVA11;10;105,00;;;;",
            "2026-01-05;compra;ITSA4;100;99,00;;;;",  # the next year does not count
        ),
    ).closing(2025)
    assert values(closed) == [
        ("saldo_inicial", "ITSA4", Decimal("40"), Decimal("10.05")),
        ("prejuizo_anterior", "COMUM", None, Decimal("13")),
    ]
    assert closed.warnings == ()
    assert closing_csv(closed).splitlines()[1] == "2025-12-31;saldo_inicial;ITSA4;40;10,05"


def test_tax_below_the_minimum_goes_to_the_next_year(tmp_path: Path) -> None:
    # 2025: gain of 40 on an ETF, tax of 6: below 10. 2026: gain of 40, 6 + 6 = 12.
    old = overview(
        tmp_path,
        "old.csv",
        rows("2025-11-03;compra;BOVA11;10;100,00;;;;", "2025-12-02;venda;BOVA11;10;104,00;;;;"),
    )
    saved = closing_csv(old.closing(2025))
    assert saved.splitlines()[1] == "2025-12-31;imposto_acumulado;;;6,00"
    (tmp_path / "saldo.csv").write_text(saved, encoding="utf-8")
    new = rows("2026-02-02;compra;BOVA11;10;100,00;;;;", "2026-03-03;venda;BOVA11;10;104,00;;;;")
    result = overview(tmp_path, "new.csv", new, tmp_path / "saldo.csv")
    assert not result.inputs.unsupported
    (march,) = [m for m in result.year(2026).report.monthly_table if m.month == "2026-03"]
    assert march.darf is not None
    assert march.darf.amount == Decimal("12.00")


@pytest.mark.parametrize("seed", range(12))
def test_starting_from_the_file_gives_the_same_year(tmp_path: Path, seed: int) -> None:
    rng = random.Random(seed)
    held = dict.fromkeys(("PETR4", "BOVA11", "HGLG11", "TAEE11"), 0)
    years: dict[int, list[tuple[object, ...]]] = {2025: [], 2026: []}
    for year, lines in years.items():
        for month in range(1, 13):
            for ticker in held:
                for day in sorted(rng.sample(range(2, 27), rng.randint(0, 2))):
                    price = f"{rng.randint(1000, 9000) / 100:.2f}".replace(".", ",")
                    quantity = rng.randint(1, 90)
                    side = "compra"
                    if held[ticker] and rng.random() < 0.6:
                        side, quantity = "venda", rng.randint(1, held[ticker])
                    held[ticker] += quantity if side == "compra" else -quantity
                    lines.append((f"{year}-{month:02d}-{day:02d}", side, ticker, quantity, price))

    def text(year: int) -> str:
        return rows(*(";".join(map(str, line)) + ";1,37;0,02;;" for line in years[year]))

    full = overview(tmp_path, "a.csv", text(2025) + text(2026).partition("\n")[2])
    assert not full.inputs.unsupported
    saved = tmp_path / "saldo_2025.csv"
    saved.write_text(closing_csv(full.closing(2025)), encoding="utf-8")
    fresh = overview(tmp_path, "b.csv", text(2026), saved)
    assert not fresh.inputs.unsupported

    expected, got = full.year(2026).report, fresh.year(2026).report
    cent = Decimal("0.000001")
    assert [(m.month, m.darf) for m in got.monthly_table] == [
        (m.month, m.darf) for m in expected.monthly_table
    ]
    for mine, reference in zip(got.monthly_table, expected.monthly_table, strict=True):
        assert abs(mine.tax_due - reference.tax_due) < cent
        for bucket, loss in reference.loss_balances.items():
            assert abs(mine.loss_balances[bucket] - loss) < cent
    assets = {a.ticker: (a.quantity, a.cost_previous_year, a.cost) for a in got.assets}
    for a in expected.assets:
        quantity, before, after = assets[a.ticker]
        assert quantity == a.quantity
        assert abs(before - a.cost_previous_year) < cent
        assert abs(after - a.cost) < cent


def test_a_year_that_is_not_over_is_refused(tmp_path: Path) -> None:
    result = overview(tmp_path, "ops.csv", rows("2027-01-04;compra;ITSA4;10;10,00;;;;"))
    with pytest.raises(UnsupportedOperationError, match="ainda não terminou"):
        result.closing(2027)


def test_a_balance_after_the_year_is_refused(tmp_path: Path) -> None:
    result = overview(tmp_path, "ops.csv", rows("2026-06-30;saldo_inicial;ITSA4;10;10,00;;;;"))
    with pytest.raises(UnsupportedOperationError, match="30/06/2026"):
        result.closing(2025)


def test_open_options_are_named(tmp_path: Path) -> None:
    closed = overview(
        tmp_path,
        "ops.csv",
        rows(
            "2025-12-01;compra;PETR4;100;30,00;;;;",
            "2025-12-10;venda;PETRB300;100;1,00;;;;",
            "2025-12-10;compra;VALEB600;100;1,00;;;;",
        ),
    ).closing(2025)
    assert [row.ticker for row in closed.rows] == ["PETR4"]
    (warning,) = closed.warnings
    assert "PETRB300" in warning
    assert "VALEB600" in warning


def test_settlements_of_the_last_days_are_in_the_balance(tmp_path: Path) -> None:
    label = "Transferência - Liquidação"

    def settled(day: str, ticker: str) -> list[object]:
        return ["Debito", day, label, f"{ticker} - X", "XP", 100, 30, 3000]

    statement = xlsx(
        tmp_path, [MOVEMENT_HEADER, settled("02/01/2026", "PETR4"), settled("20/01/2026", "VALE3")]
    )
    balance = rows("2025-12-31;prejuizo_anterior;COMUM;;13,00;;;;")
    inputs = overview(tmp_path, "saldo.csv", balance, statement).inputs
    (missing,) = inputs.unsupported
    assert "VALE3 em 01/2026" in missing
    assert "PETR4" not in missing
    assert any("PETR4 liquidados nos primeiros dias" in w for w in inputs.warnings)


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("2025-12-30;imposto_acumulado;;;6,00;;;;", "último dia de um mês"),
        ("2025-12-31;imposto_acumulado;COMUM;;6,00;;;;", "não usa a coluna ticker"),
        ("2025-12-31;imposto_acumulado;;;0;;;;", "imposto acumulado"),
    ],
)
def test_carried_tax_rows_refused(tmp_path: Path, row: str, message: str) -> None:
    (refused,) = overview(tmp_path, "ops.csv", rows(row)).inputs.unsupported
    assert message in refused


def test_command_and_page(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    content = rows("2025-03-03;compra;ITSA4;100;10,00;5,00;;;")
    source = tmp_path / "ops.csv"
    source.write_text(content, encoding="utf-8")
    target = tmp_path / "out" / "saldo.csv"
    command = ["--sem-aviso", "fechar", str(source), "--ano", "2025", "--saida", str(target)]
    assert main(command) == EXIT_OK
    assert target.read_bytes().decode().splitlines()[1].startswith("2025-12-31;saldo_inicial;ITSA4")
    assert main(command) == EXIT_ERROR  # never over an existing file
    capsys.readouterr()
    page = analyze_files([("ops.csv", content.encode())], TODAY)
    assert page["fechamento"]["2025"]["csv"].encode() == target.read_bytes()
    assert "2027" not in page["fechamento"]


# --- calendar


def status(period: str, due: date, state: DarfState = DarfState.DUE) -> DarfStatus:
    amount = Decimal("91.81")
    return DarfStatus(Darf("6015", period, due, amount), state, Decimal(0), amount, (), None, ())


def test_calendar_has_only_what_is_still_to_pay() -> None:
    today = date(2026, 6, 10)
    text = darf_calendar(
        [
            status("2026-04", date(2026, 5, 29), DarfState.OVERDUE),
            status("2026-05", date(2026, 6, 30)),
            status("2026-03", date(2026, 4, 30), DarfState.PAID),
        ],
        today,
    )
    assert text.count("BEGIN:VEVENT") == 1
    assert "DTSTART;VALUE=DATE:20260630\r\n" in text
    assert "DTEND;VALUE=DATE:20260701\r\n" in text
    assert "SUMMARY:Pagar DARF 6015 de 05/2026\r\n" in text
    assert "TRIGGER:-P4DT15H" in text
    assert "TRIGGER:-P0DT15H" in text
    assert "91" not in text.replace("20260", "")  # calendars go to online services
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))
    assert "\n" not in text.replace("\r\n", "")
    unfolded = text.replace("\r\n ", "")
    assert "confira feriados do seu estado e da sua cidade.\r\n" in unfolded


def test_calendar_with_nothing_to_pay() -> None:
    paid = status("2026-03", date(2026, 4, 30), DarfState.PAID)
    assert darf_calendar([paid], date(2026, 6, 10)) == ""
