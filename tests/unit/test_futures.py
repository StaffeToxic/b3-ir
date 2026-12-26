"""Futures contracts (specs/013-futures). Every expected value is computed by hand."""

import random
from datetime import date
from decimal import Decimal
from fractions import Fraction
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from b3_ir.cli import main
from b3_ir.domain.explain import explain
from b3_ir.domain.minimum_tax import exchange_income
from b3_ir.domain.models import Category, MonthlyAssessment
from b3_ir.errors import UnsupportedOperationError
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.report.csv_out import closing_csv, write_annual_csv
from b3_ir.report.explain_text import explanation_report
from b3_ir.report.json_out import to_jsonable
from b3_ir.report.package import build_package
from tests.unit.note_pdf import pdf_page
from tests.unit.test_b3_statements import xlsx

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;corretora"
TODAY = date(2028, 2, 1)
EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "operacoes.csv"


def write(folder: Path, name: str, *lines: str) -> Path:
    path = folder / name
    path.write_text("\n".join((HEADER, *lines)) + "\n", encoding="utf-8")
    return path


def overview(tmp_path: Path, *lines: str) -> Overview:
    return Overview.build(load_inputs([write(tmp_path, "f.csv", *lines)]), TODAY)


def months(view: Overview, year: int = 2026) -> dict[str, MonthlyAssessment]:
    return {m.month: m for m in view.year(year).report.monthly_table}


def test_position_across_months_counts_when_it_is_closed(tmp_path: Path) -> None:
    # Adjustments: 300 - 100 + 900 = 1,100. Costs: 2 + 1 + 2 = 5. Result: 1,095, all in
    # February (IN RFB 1.585/2015, art. 61), none in January.
    # Tax: 1,095 x 15% = 164.25, less 0.05 of IRRF = 164.20.
    view = overview(
        tmp_path,
        "2026-01-29;futuro_ajuste;WDOH26;;300,00;2,00;;",
        "2026-01-30;futuro_ajuste;WDOH26;;-100,00;1,00;;",
        "2026-02-03;futuro_encerramento;WDOH26;;900,00;2,00;0,05;",
    )
    assert not view.inputs.unsupported
    (month,) = months(view).values()
    assert month.month == "2026-02"
    assert month.results[Category.FUTURE_SWING] == Decimal("1095.00")
    assert month.darf is not None
    assert (month.darf.code, month.darf.amount) == ("6015", Decimal("164.20"))
    assert month.darf.due_date == date(2026, 3, 31)
    assert any("contam todos em 02/2026" in w for w in view.inputs.warnings)


def test_day_trade_and_common_do_not_offset_each_other(tmp_path: Path) -> None:
    # Day trade: 500 - 5 = 495 and -120 - 5 = -125: 370 x 20% = 74.00.
    # Common: -300 - 1 = -301, kept as a loss. IRRF of the first day: 495 x 1% = 4.95.
    # 74.00 - 4.95 = 69.05.
    view = overview(
        tmp_path,
        "2026-02-05;futuro_day_trade;WING26;;500,00;5,00;4,95;",
        "2026-02-06;futuro_day_trade;WING26;;-120,00;5,00;;",
        "2026-02-06;futuro_ajuste;DOLH26;;-300,00;1,00;;",
        "2026-02-09;futuro_encerramento;DOLH26;;0;0;;",
    )
    month = months(view)["2026-02"]
    assert month.results[Category.FUTURE_DAY] == Decimal("370.00")
    assert month.results[Category.FUTURE_SWING] == Decimal("-301.00")
    assert month.loss_balances == {"comum": 301, "day_trade": 0, "fii": 0}
    assert month.darf is not None
    assert month.darf.amount == Decimal("69.05")


def test_stock_loss_offsets_a_common_gain_and_there_is_no_exemption(tmp_path: Path) -> None:
    # January: stock loss of 1,000 x (30 - 29.60) = 400. February: futures gain of 1,000,
    # without any exemption although nothing was sold above R$ 20 mil.
    # (1,000 - 400) x 15% = 90.
    view = overview(
        tmp_path,
        "2026-01-05;compra;PETR4;1000;30,00;;;",
        "2026-01-20;venda;PETR4;1000;29,60;;;",
        "2026-02-10;futuro_ajuste;INDJ26;;400,00;;;",
        "2026-02-11;futuro_encerramento;INDJ26;;600,00;;;",
    )
    month = months(view)["2026-02"]
    assert month.exempt == 0
    assert month.darf is not None
    assert month.darf.amount == Decimal("90.00")


def test_futures_loss_offsets_a_stock_gain_but_not_a_day_trade(tmp_path: Path) -> None:
    # Futures loss of 500 in January. February: 1,000 shares, 30 -> 31 = 1,000 above the
    # limit of R$ 20 mil: (1,000 - 500) x 15% = 75. Day trade: 100 x 20% = 20. Total 95.
    view = overview(
        tmp_path,
        "2026-01-12;futuro_ajuste;WING26;;-200,00;;;",
        "2026-01-13;futuro_encerramento;WING26;;-300,00;;;",
        "2026-02-02;compra;PETR4;1000;30,00;;;",
        "2026-02-10;venda;PETR4;1000;31,00;;;",
        "2026-02-11;futuro_day_trade;WINJ26;;100,00;;;",
    )
    month = months(view)["2026-02"]
    assert month.darf is not None
    assert month.darf.amount == Decimal("95.00")


def test_tax_below_ten_reais_waits(tmp_path: Path) -> None:
    # 40 x 20% = 8 in January, below 10; plus 30 x 20% = 6 in February: 14.
    view = overview(
        tmp_path,
        "2026-01-12;futuro_day_trade;WING26;;40,00;;;",
        "2026-02-12;futuro_day_trade;WINJ26;;30,00;;;",
    )
    result = months(view)
    assert result["2026-01"].darf is None
    assert result["2026-01"].carryover == Decimal("8.00")
    assert result["2026-02"].darf is not None
    assert result["2026-02"].darf.amount == Decimal("14.00")


def test_partial_close(tmp_path: Path) -> None:
    # Two contracts. January: adjustments of 100 + 60 = 160, costs of 4. One contract closed
    # on 13/01, with 90 of adjustments and 2 of costs: 88 in January.
    # February: the rest is 160 - 90 = 70, plus 30 = 100; costs 4 - 2 + 1 = 3: 97.
    view = overview(
        tmp_path,
        "2026-01-12;futuro_ajuste;WING26;;100,00;4,00;;",
        "2026-01-13;futuro_ajuste;WING26;;60,00;;;",
        "2026-01-13;futuro_parcial;WING26;;90,00;2,00;;",
        "2026-02-02;futuro_encerramento;WING26;;30,00;1,00;;",
    )
    result = months(view)
    assert result["2026-01"].results[Category.FUTURE_SWING] == Decimal("88.00")
    assert result["2026-02"].results[Category.FUTURE_SWING] == Decimal("97.00")


def test_contracts_and_brokers_are_kept_apart(tmp_path: Path) -> None:
    # Only WINJ26 at broker A is closed: 100 + 1 = 101.
    view = overview(
        tmp_path,
        "2026-03-02;futuro_ajuste;WINJ26;;100,00;;;A",
        "2026-03-02;futuro_ajuste;WINJ26;;1000,00;;;B",
        "2026-03-02;futuro_ajuste;WINM26;;5000,00;;;A",
        "2026-03-03;futuro_encerramento;WINJ26;;1,00;;; a ",
    )
    (month,) = months(view).values()
    assert month.results[Category.FUTURE_SWING] == Decimal("101.00")
    open_ones = [w for w in view.inputs.warnings if "em aberto, com ajustes" in w]
    assert len(open_ones) == 2


def test_new_position_on_the_day_of_a_close(tmp_path: Path) -> None:
    # Rows of one day follow the file: the second position starts after the first ends.
    view = overview(
        tmp_path,
        "2026-03-02;futuro_ajuste;WINJ26;;100,00;;;",
        "2026-03-03;futuro_encerramento;WINJ26;;10,00;;;",
        "2026-03-03;futuro_ajuste;WINJ26;;7,00;;;",
        "2026-04-01;futuro_encerramento;WINJ26;;5,00;;;",
    )
    result = months(view)
    assert result["2026-03"].results[Category.FUTURE_SWING] == Decimal("110.00")
    assert result["2026-04"].results[Category.FUTURE_SWING] == Decimal("12.00")


def test_open_position_has_no_tax_and_is_named(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-03-02;futuro_ajuste;WINJ26;;1000,00;1,00;;")
    assert months(view) == {}
    assert view.ledger.open_positions() == []
    warning = next(w for w in view.inputs.warnings if "em aberto, com ajustes" in w)
    assert "R$ 1000,00" in warning
    assert "04/2026" in warning


def test_one_row_with_the_whole_sum_asks_to_check(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-03-03;futuro_encerramento;WINJ26;;10,00;1,00;;")
    assert months(view)["2026-03"].results[Category.FUTURE_SWING] == Decimal("9.00")
    assert any("sem linhas futuro_ajuste" in w for w in view.inputs.warnings)


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("2026-03-02;futuro_ajuste;DI1F27;;10,00;;;", "contrato futuro desconhecido"),
        ("2026-03-02;futuro_ajuste;WIN;;10,00;;;", "código completo"),
        ("2026-03-02;futuro_ajuste;WINA26;;10,00;;;", "contrato futuro desconhecido"),
        ("2026-05-04;futuro_day_trade;WINJ26;;10,00;;;", "venceu em 04/2026"),
        ("2026-03-02;futuro_day_trade;WINJ26;;;1,00;;", "exige o ajuste em reais"),
        ("2026-03-02;futuro_day_trade;WINJ26;2;10,00;;;", "não usa a coluna quantidade"),
        ("2026-03-02;futuro_day_trade;WINJ26;;10,00;-1,00;;", "não podem ser negativos"),
        ("2026-03-02;futuro_ajuste;WINJ26;;10,00;;0,01;", "não usa a coluna irrf"),
    ],
)
def test_refused_rows(tmp_path: Path, line: str, reason: str) -> None:
    (message,) = load_inputs([write(tmp_path, "f.csv", line)]).unsupported
    assert "linha 2" in message
    assert reason in message


@pytest.mark.parametrize(
    ("lines", "reason"),
    [
        (("2026-03-03;futuro_parcial;WINJ26;;10,00;;;",), "não há linhas futuro_ajuste"),
        (
            (
                "2026-03-02;futuro_ajuste;WINJ26;;10,00;1,00;;",
                "2026-03-03;futuro_parcial;WINJ26;;10,00;2,00;;",
            ),
            "só somam R$ 1,00",
        ),
    ],
)
def test_broken_position_does_not_stop_the_rest(
    tmp_path: Path, lines: tuple[str, ...], reason: str
) -> None:
    view = overview(tmp_path, *lines, "2026-03-04;futuro_day_trade;WINJ26;;100,00;;;")
    (message,) = view.inputs.unsupported
    assert reason in message
    results = months(view)["2026-03"].results
    assert results[Category.FUTURE_DAY] == 100
    assert Category.FUTURE_SWING not in results


def test_a_trade_row_is_refused_and_the_adjustments_stay(tmp_path: Path) -> None:
    view = overview(
        tmp_path,
        "2026-03-04;compra;WINJ26;1;130000,00;;;",
        "2026-03-04;futuro_day_trade;WINJ26;;100,00;;;",
    )
    (message,) = view.inputs.unsupported
    assert "não entra como compra ou venda" in message
    assert months(view)["2026-03"].results[Category.FUTURE_DAY] == 100


def _statement(tmp_path: Path) -> Path:
    header = [
        "Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento",
        "Instituição", "Código de Negociação", "Quantidade", "Preço", "Valor",
    ]  # fmt: skip
    trades = [
        [day, side, "Mercado Futuro", "-", "CORRETORA", code, 1, 130000, 26000]
        for day, side, code in (
            ("04/03/2026", "Compra", "WINJ26"),
            ("04/03/2026", "Venda", "WINJ26"),
            ("05/03/2026", "Compra", "WINJ26"),
            ("05/03/2026", "Compra", "DI1F27"),
        )
    ]
    return xlsx(tmp_path, [header, *trades])


def test_statement_trades_ask_for_the_adjustment_of_each_day(tmp_path: Path) -> None:
    statement = _statement(tmp_path)
    typed = write(tmp_path, "f.csv", "2026-03-04;futuro_day_trade;WINJ26;;100,00;;;")
    messages = load_inputs([statement, typed]).unsupported
    (missing,) = [m for m in messages if "WINJ26" in m]
    (other,) = [m for m in messages if "WINJ26" not in m]
    assert "em 05/03/2026. Lance" in missing
    assert "fora do escopo" in other  # DI1 is not computed


def test_bmf_note_points_to_the_csv(tmp_path: Path) -> None:
    # Synthetic text, only to exercise the message: no official BM&F sample was found.
    pytest.importorskip("correpy")
    path = tmp_path / "nota.pdf"
    path.write_bytes(
        pdf_page(
            [
                (20.0, 775.0, "Nr. nota"),
                (20.0, 760.0, "12345  Data pregão 02/03/2026"),
                (20.0, 300.0, "Ajuste de posição Ajuste day trade"),
            ]
        )
    )
    (message,) = load_inputs([path]).unsupported
    assert "nenhum negócio reconhecido" in message
    assert "BM&F" in message


def test_closing_carries_the_open_adjustments(tmp_path: Path) -> None:
    # 2025 leaves 300 - 5 = 295. 2026: 295 + 105 - 1 = 399 -> 59.85 of tax.
    old = write(
        tmp_path,
        "old.csv",
        '2025-12-29;futuro_ajuste;WING26;;500,00;5,00;;"Casa; B"',
        '2025-12-30;futuro_ajuste;WING26;;-200,00;;;"Casa; B"',
    )
    closed = Overview.build(load_inputs([old]), TODAY).closing(2025)
    text = closing_csv(closed)
    assert text.splitlines() == [
        "data;tipo;ticker;quantidade;preco;corretora",
        '2025-12-31;futuro_ajuste;WING26;;295,00;"Casa; B"',
    ]
    saved = tmp_path / "saldo.csv"
    saved.write_text(text, encoding="utf-8")
    new = write(
        tmp_path, "new.csv", '2026-01-05;futuro_encerramento;WING26;;105,00;1,00;;"Casa; B"'
    )
    fresh = Overview.build(load_inputs([saved, new]), TODAY)
    whole = Overview.build(load_inputs([old, new]), TODAY)
    for view in (fresh, whole):
        (month,) = months(view).values()
        assert month.results[Category.FUTURE_SWING] == Decimal("399.00")
        assert month.darf is not None
        assert month.darf.amount == Decimal("59.85")


def test_closing_without_open_futures_keeps_the_usual_format(tmp_path: Path) -> None:
    view = overview(tmp_path, "2026-03-04;futuro_day_trade;WINJ26;;-100,00;;;")
    (row,) = view.closing(2026).rows
    assert (row.kind, row.ticker, row.price) == ("prejuizo_anterior", "DAY_TRADE", 100)
    assert closing_csv(view.closing(2026)).startswith("data;tipo;ticker;quantidade;preco\r\n")


def test_annual_guide_explanation_package_and_minimum_tax(tmp_path: Path) -> None:
    # Common 1,095 and day trade 495: tax of 164.25 + 99 = 263.25; IRRF of 0.05 + 4.95 = 5.
    view = overview(
        tmp_path,
        "2026-02-02;futuro_ajuste;WDOH26;;200,00;3,00;;",
        "2026-02-03;futuro_encerramento;WDOH26;;900,00;2,00;0,05;",
        "2026-02-05;futuro_day_trade;WING26;;500,00;5,00;4,95;",
    )
    year = view.year(2026)
    assert year.report.assets == ()
    (entry,) = [e for e in year.guide.entries if e.id == "mes-2026-02"]
    amounts = {v.label: v.amount for v in entry.values}
    assert amounts["Operações Comuns"] == Decimal("1095.00")
    assert amounts["Operações Day-Trade"] == Decimal("495.00")
    assert amounts["IRRF em Operações Comuns"] == Decimal("0.05")
    assert amounts["IRRF em Day-Trade"] == Decimal("4.95")

    text = explanation_report(explain(view.ledger.realized, 2026, 2))
    assert "WDOH26, contrato futuro, posição encerrada" in text
    assert "ajustes somados de R$ 1.100,00, taxas de R$ 5,00: lucro de R$ 1.095,00" in text
    assert "Lei 11.051/2004, art. 32" in text
    assert "Contratos futuros também não têm essa isenção" in text

    income = exchange_income(view.ledger.realized, [], 2026)
    assert (income.net_gains, income.tax_on_gains) == (Decimal("1590.00"), Decimal("263.25"))

    names = {
        Path(name).name: ZipFile(BytesIO(build_package(view, 2026))).read(name).decode("utf-8-sig")
        for name in ZipFile(BytesIO(build_package(view, 2026))).namelist()
    }
    assert names["futuros.csv"].count("WDOH26") == 2
    assert "futuros.csv" in names["LEIA-ME.txt"]
    header, row = names["renda_variavel.csv"].splitlines()
    february = dict(zip(header.split(";"), row.split(";"), strict=True))
    assert february["futuros_comum"] == "1095,00"
    assert february["futuros_day_trade"] == "495,00"


def test_files_without_futures_do_not_mention_them(tmp_path: Path) -> None:
    view = Overview.build(load_inputs([EXAMPLE]), TODAY)
    year = view.year(2026)
    assert "futuro" not in str(to_jsonable(year.report)).lower()
    write_annual_csv(year.report, tmp_path)
    assert "futuro" not in (tmp_path / "renda_variavel.csv").read_text(encoding="utf-8-sig")
    archive = ZipFile(BytesIO(build_package(view, 2026)))
    assert not any("futuros" in name for name in archive.namelist())
    for name in archive.namelist():
        assert "futuro" not in archive.read(name).decode("utf-8-sig").lower(), name


def test_monthly_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(tmp_path, "f.csv", "2026-02-05;futuro_day_trade;WING26;;500,00;5,00;4,95;")
    assert main(["mensal", str(path)]) == 0
    out = capsys.readouterr().out
    assert "Futuros (day trade)" in out
    assert "DARF 6015: R$ 94,05" in out  # 495 x 20% = 99; 99 - 4.95


# --- Random rows against a separate calculation, in whole cents and exact fractions ---


def _reais(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100},{abs(cents) % 100:02d}"


@pytest.mark.parametrize("seed", range(40))
def test_random_rows_against_a_simple_calculation(tmp_path: Path, seed: int) -> None:
    rng = random.Random(seed)
    lines: list[str] = []
    common: dict[tuple[int, int], int] = {}
    day_trade: dict[tuple[int, int], int] = {}
    withheld: dict[tuple[int, int], int] = {}
    contracts = ("WINZ27", "WDOF28", "INDZ27", "DOLF28")
    held: dict[str, list[int]] = {}  # contract -> [adjustments, costs]

    def add(where: dict[tuple[int, int], int], month: tuple[int, int], cents: int) -> None:
        where[month] = where.get(month, 0) + cents

    for month in [(year, number) for year in (2026, 2027) for number in range(1, 13)]:
        for day in sorted(rng.sample(range(1, 28), rng.randint(0, 6))):
            when = f"{month[0]}-{month[1]:02d}-{day:02d}"
            code = rng.choice(contracts)
            amount, costs = rng.randint(-40000, 45000), rng.randint(0, 500)
            tax = rng.randint(0, 300)
            action = rng.choice(("day", "adjust", "adjust", "partial", "close", "etf"))
            if action == "day":
                kind = "futuro_day_trade"
                add(day_trade, month, amount - costs)
                add(withheld, month, tax)
            elif action == "etf":  # bought and sold on different days: an ordinary trade
                price = rng.randint(5000, 9000)
                lines.append(f"{when};compra;BOVA11;10;{_reais(price)};;;")
                sold = rng.randint(5000, 9000)
                lines.append(f"{when[:8]}28;venda;BOVA11;10;{_reais(sold)};;;")
                continue
            elif action == "partial" and code in held:
                kind = "futuro_parcial"
                costs = rng.randint(0, held[code][1])
                held[code][0] -= amount
                held[code][1] -= costs
                add(common, month, amount - costs)
                add(withheld, month, tax)
            elif action == "close":
                kind = "futuro_encerramento"
                before = held.pop(code, [0, 0])
                add(common, month, before[0] + amount - before[1] - costs)
                add(withheld, month, tax)
            else:
                kind, tax = "futuro_ajuste", 0
                total = held.setdefault(code, [0, 0])
                total[0] += amount
                total[1] += costs
            line = f"{when};{kind};{code};;{_reais(amount)};{_reais(costs)};{_reais(tax)};"
            lines.append(line)

    # The ETF is bought and sold in the same month: its result needs no average across months.
    bought: dict[tuple[int, int], int] = {}
    for line in lines:
        cells = line.split(";")
        if cells[2] == "BOVA11":
            month = (int(cells[0][:4]), int(cells[0][5:7]))
            cents = int(cells[4].replace(",", "")) * 10
            add(bought, month, cents if cells[1] == "venda" else -cents)
    for month, cents in bought.items():
        add(common, month, cents)

    view = overview(tmp_path, *lines)
    assert not view.inputs.unsupported
    loss = {"common": Fraction(0), "day": Fraction(0)}
    credit = waiting = Fraction(0)
    for month in [(year, number) for year in (2026, 2027) for number in range(1, 13)]:
        if month[1] == 1:
            credit = Fraction(0)
        due = Fraction(0)
        for name, results, rate in (
            ("common", common, Fraction(15, 100)),
            ("day", day_trade, Fraction(20, 100)),
        ):
            net = Fraction(results.get(month, 0)) - loss[name]
            loss[name] = max(-net, Fraction(0))
            due += max(net, Fraction(0)) * rate
        credit += withheld.get(month, 0)
        used = min(due, credit)
        credit -= used
        total = int(due - used + waiting + Fraction(1, 2))  # whole cents, half up
        expected = total if total >= 1000 else 0
        waiting = Fraction(0 if expected else total)
        table = months(view, month[0]) if month[0] in view.years else {}
        found = table.get(f"{month[0]}-{month[1]:02d}")
        darf = found.darf.amount if found and found.darf else Decimal(0)
        assert int(darf * 100) == expected, month
        if found:
            # The average price of the ETF may be a repeating decimal.
            for bucket, name in (("comum", "common"), ("day_trade", "day")):
                difference = Fraction(found.loss_balances[bucket]) * 100 - loss[name]
                assert abs(difference) < Fraction(1, 10**9)


def test_simulated_sale_of_a_future_is_refused(tmp_path: Path) -> None:
    path = write(tmp_path, "f.csv", "2026-02-05;futuro_day_trade;WING26;;500,00;;;")
    assert main(["simular", str(path), "--vender", "WING26:1:100"]) == 1


def test_error_type_of_a_broken_position() -> None:
    from b3_ir.domain.future_entries import FutureEntry, FutureEntryKind
    from b3_ir.domain.futures import settle_futures

    entry = FutureEntry(
        date(2026, 3, 3), "WINJ26", FutureEntryKind.PARTIAL_CLOSE,
        Decimal(1), Decimal(0), Decimal(0), "x",
    )  # fmt: skip
    with pytest.raises(UnsupportedOperationError):
        settle_futures([entry])
