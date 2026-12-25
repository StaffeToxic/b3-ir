"""Opening positions, prior losses, ticker changes and capital returns, from CSV to report."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_OK, main
from b3_ir.domain.annual import build_annual_report
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import AnnualReport, AssetClass, LossBucket, PriorLoss, TradeType
from b3_ir.domain.positions import PositionLedger, RealizedResult, build_positions
from b3_ir.errors import UnsupportedOperationError
from b3_ir.inputs import Inputs, load_inputs
from b3_ir.web.analysis import analyze_files

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;novo_ticker\n"


def load(tmp_path: Path, *rows: str) -> Inputs:
    path = tmp_path / "ops.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return load_inputs([path])


def ledger(inputs: Inputs, until: date | None = None) -> PositionLedger:
    return build_positions(inputs.classified(), inputs.events, until)


def held(result: PositionLedger) -> dict[str, tuple[Decimal, Decimal]]:
    return {p.ticker: (p.quantity, p.total_cost) for p in result.open_positions()}


def annual(inputs: Inputs, year: int) -> AnnualReport:
    return build_annual_report(
        inputs.classified(), inputs.events, inputs.income, year, inputs.prior_losses
    )


@pytest.fixture
def unchecked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hand the ledger a history that load_inputs would set aside, to test its own refusal."""
    monkeypatch.setattr("b3_ir.inputs._set_aside_unbalanced", lambda inputs: None)


# --- opening position


def test_opening_position_feeds_the_average_price(tmp_path: Path) -> None:
    # 100 @ 10 = 1,000; +100 @ 12 + 10 costs = 1,210 -> 200 shares, 2,210, avg 11.05.
    # Sell 50 @ 13: 650 - 552.50 = 97.50; left 150 shares, 1,657.50.
    result = ledger(
        load(
            tmp_path,
            "2025-12-31;saldo_inicial;ITSA4;100;10;;;",
            "2026-01-05;compra;ITSA4;100;12;10;;",
            "2026-02-02;venda;ITSA4;50;13;;;",
        )
    )
    assert result.realized[0].result == Decimal("97.50")
    assert held(result) == {"ITSA4": (Decimal("150"), Decimal("1657.50"))}


def test_until_before_the_opening_date_leaves_it_out(tmp_path: Path) -> None:
    inputs = load(tmp_path, "2025-12-31;saldo_inicial;ITSA4;100;10;;;")
    assert held(ledger(inputs, date(2025, 12, 30))) == {}
    assert held(ledger(inputs, date(2025, 12, 31))) == {"ITSA4": (Decimal(100), Decimal(1000))}


@pytest.mark.parametrize(
    "row",
    [
        "2025-06-30;compra;ITSA4;10;9;;;",  # on the date itself
        "2025-03-03;compra;ITSA4;10;9;;;",
        "2025-06-30;bonificacao;ITSA4;10;5;;;",
        "2025-06-30;restituicao_capital;ITSA4;;5;;;",
        "2025-06-30;troca_ticker;ITSA4;10;;;;PETR4",
        "2025-06-30;troca_ticker;PETR4;10;;;;ITSA4",
    ],
)
@pytest.mark.usefixtures("unchecked")
def test_history_up_to_the_opening_date_is_refused(tmp_path: Path, row: str) -> None:
    inputs = load(tmp_path, "2025-06-30;saldo_inicial;ITSA4;100;10;;;", row)
    with pytest.raises(UnsupportedOperationError, match=r"ITSA4 em 2025-06-30.*duas vezes"):
        ledger(inputs)
    # Also refused when the cut-off date hides the opening row.
    with pytest.raises(UnsupportedOperationError, match="duas vezes"):
        ledger(inputs, date(2025, 1, 31))


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (
            ("2025-06-30;saldo_inicial;ITSA4;1;10;;;", "2025-03-03;compra;ITSA4;1;9;;;"),
            "duas vezes",
        ),
        (("2026-02-02;troca_ticker;ITSA4;10;;;;BHIA3",), "sem posição"),
    ],
)
def test_inconsistent_history_is_reported_and_left_out(
    tmp_path: Path, rows: tuple[str, ...], message: str
) -> None:
    inputs = load(tmp_path, *rows, "2026-01-05;compra;PETR4;10;30;;;")
    assert len(inputs.unsupported) == 1
    assert message in inputs.unsupported[0]
    kept = build_ledger(inputs.classified(), inputs.events)
    assert [p.ticker for p in kept.open_positions()] == ["PETR4"]


def test_history_of_other_tickers_is_accepted(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2025-06-30;saldo_inicial;ITSA4;100;10;;;",
        "2025-03-03;compra;PETR4;10;30;;;",
    )
    assert set(held(ledger(inputs))) == {"ITSA4", "PETR4"}


@pytest.mark.usefixtures("unchecked")
def test_two_openings_for_a_ticker_are_refused(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2025-06-30;saldo_inicial;ITSA4;100;10;;;",
        "2025-12-31;saldo_inicial;ITSA4;100;10;;;",
    )
    with pytest.raises(UnsupportedOperationError, match=r"ITSA4 em 2025-12-31.*2025-06-30"):
        ledger(inputs)


def test_annual_report_says_the_year_end_before_the_opening_is_unknown(tmp_path: Path) -> None:
    inputs = load(tmp_path, "2025-06-30;saldo_inicial;ITSA4;100;10;;;")
    report = annual(inputs, 2025)
    assert (report.assets[0].cost_previous_year, report.assets[0].cost) == (0, Decimal("1000"))
    assert "ITSA4 é de 30/06/2025: a situação em 31/12/2024 não" in report.warnings[0]
    before = annual(inputs, 2024)
    assert before.assets == ()
    assert "31/12/2023 e 31/12/2024" in before.warnings[0]
    # Opening on 31/12: both year-ends of the next return are known.
    exact = load(tmp_path, "2025-12-31;saldo_inicial;ITSA4;100;10;;;")
    assert not any("saldo inicial" in w for w in annual(exact, 2026).warnings)
    assert annual(exact, 2026).assets[0].cost_previous_year == Decimal("1000")


def test_refused_and_heuristic_openings(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2025-12-31;saldo_inicial;IMAB11;10;100;;;",
        "2025-12-31;saldo_inicial;ZZZZ11;10;100;;;",
    )
    assert set(held(ledger(inputs))) == {"ZZZZ11"}
    assert "IMAB11" in inputs.unsupported[0]
    assert inputs.warnings == ["ZZZZ11 classificado como FII por heurística; confirme"]


# --- ticker change


def test_ticker_change_moves_the_whole_cost(tmp_path: Path) -> None:
    # VIIA3 100 @ 20 = 2,000 -> 10 BHIA3 costing 2,000, the same day it trades:
    # sell 4 @ 250 = 1,000 - 800 = 200; left 6 shares, 1,200.
    inputs = load(
        tmp_path,
        "2025-03-03;compra;VIIA3;100;20;;;",
        "2026-02-02;venda;BHIA3;4;250;;;",
        "2026-02-02;troca_ticker;VIIA3;10;;;;BHIA3",
    )
    result = ledger(inputs)
    assert result.realized[0].result == Decimal("200")
    assert held(result) == {"BHIA3": (Decimal("6"), Decimal("1200"))}

    assets = {a.ticker: a for a in annual(inputs, 2026).assets}
    old, new = assets["VIIA3"], assets["BHIA3"]
    assert (old.quantity, old.cost_previous_year, old.cost) == (0, Decimal("2000"), 0)
    assert (new.quantity, new.cost_previous_year, new.cost) == (6, 0, Decimal("1200"))


def test_ticker_change_adds_to_an_existing_position(tmp_path: Path) -> None:
    # 100 @ 20 = 2,000 into 50 @ 10 = 500 -> 50 + 10 = 60 shares, 2,500.
    inputs = load(
        tmp_path,
        "2026-01-05;compra;VIIA3;100;20;;;",
        "2026-01-05;compra;BHIA3;50;10;;;",
        "2026-02-02;troca_ticker;VIIA3;10;;;;BHIA3",
    )
    assert held(ledger(inputs)) == {"BHIA3": (Decimal("60"), Decimal("2500"))}


def test_ticker_change_takes_the_class_of_the_new_ticker(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2025-01-06;compra;JBSS3;100;30;;;",
        "2025-06-09;troca_ticker;JBSS3;50;;;;JBSS32",
    )
    assert ledger(inputs).positions["JBSS32"].asset_class is AssetClass.BDR
    assert "UNVERIFIED: troca de JBSS3 (acao) por JBSS32 (bdr)" in inputs.warnings[0]


@pytest.mark.usefixtures("unchecked")
def test_ticker_change_without_position_is_refused(tmp_path: Path) -> None:
    inputs = load(tmp_path, "2026-02-02;troca_ticker;VIIA3;10;;;;BHIA3")
    with pytest.raises(UnsupportedOperationError, match="sem posição"):
        ledger(inputs)


def test_refusal_follows_the_ticker_change(tmp_path: Path) -> None:
    # Dropping only the refused side would leave BHIA3 with 50 shares and a wrong cost.
    inputs = load(
        tmp_path,
        "2026-01-05;compra;IMAB11;10;100;;;",
        "2026-01-05;compra;BHIA3;50;10;;;",
        "2026-01-05;compra;PETR4;10;30;;;",
        "2026-02-02;troca_ticker;IMAB11;10;;;;BHIA3",
    )
    assert set(held(ledger(inputs))) == {"PETR4"}
    assert any("BHIA3 (troca de ticker com IMAB11" in item for item in inputs.unsupported)


# --- capital return


def test_capital_return_reduces_the_cost_before_a_sale_of_the_day(tmp_path: Path) -> None:
    # 100 @ 10 = 1,000 - 200 returned = 800, avg 8. Sell 50 @ 9: 450 - 400 = 50.
    result = ledger(
        load(
            tmp_path,
            "2026-01-05;compra;ITSA4;100;10;;;",
            "2026-02-02;venda;ITSA4;50;9;;;",
            "2026-02-02;restituicao_capital;ITSA4;;200;;;",
        )
    )
    assert result.realized[0].result == Decimal("50")
    assert held(result) == {"ITSA4": (Decimal("50"), Decimal("400"))}


@pytest.mark.usefixtures("unchecked")
def test_capital_return_can_take_the_whole_cost_but_not_more(tmp_path: Path) -> None:
    buy = "2026-01-05;compra;ITSA4;100;10;;;"
    whole = load(tmp_path, buy, "2026-02-02;restituicao_capital;ITSA4;;1000;;;")
    assert held(ledger(whole)) == {"ITSA4": (Decimal("100"), Decimal("0"))}
    excess = load(tmp_path, buy, "2026-02-02;restituicao_capital;ITSA4;;1000,01;;;")
    with pytest.raises(UnsupportedOperationError, match="excesso não confirmado"):
        ledger(excess)


@pytest.mark.usefixtures("unchecked")
def test_capital_return_is_confirmed_for_shares_only(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2026-01-05;compra;HGLG11;10;160;;;",
        "2026-02-02;restituicao_capital;HGLG11;;100;;;",
    )
    with pytest.raises(UnsupportedOperationError, match="só trata de ações"):
        ledger(inputs)


# --- prior losses


def realized(day: date, result: str, asset_class: AssetClass = AssetClass.ETF) -> RealizedResult:
    return RealizedResult(
        day, "X", asset_class, TradeType.SWING, Decimal("30000"), Decimal(result), Decimal(0)
    )


def prior(day: date, bucket: LossBucket, amount: str) -> PriorLoss:
    return PriorLoss(day, bucket, Decimal(amount), "x")


def test_losses_of_different_dates_offset_only_their_bucket() -> None:
    # Jul: ETF 1,000 - 400 = 600 * 15% = 90; FII 500 - 500 = 0, FII loss left 200.
    assessed = assess_years(
        [
            realized(date(2026, 7, 10), "1000"),
            realized(date(2026, 7, 10), "500", AssetClass.FII),
        ],
        2026,
        [
            prior(date(2026, 6, 30), LossBucket.COMMON, "400"),
            prior(date(2025, 12, 31), LossBucket.FII, "700"),
            prior(date(2025, 12, 31), LossBucket.DAY_TRADE, "50"),
        ],
    )
    (july,) = assessed[2026]
    assert july.month == "2026-07"
    assert july.tax_due == Decimal("90")
    assert july.loss_balances == {"comum": 0, "day_trade": 50, "fii": 200}


def test_loss_crosses_years_without_results() -> None:
    # 2024: 1,000 stated - 300 used = 700. 2026: 1,700 - 700 = 1,000 * 15% = 150.
    assessed = assess_years(
        [realized(date(2024, 5, 10), "300"), realized(date(2026, 5, 11), "1700")],
        2026,
        [prior(date(2023, 12, 31), LossBucket.COMMON, "1000")],
    )
    assert {year: len(months) for year, months in assessed.items()} == {2024: 1, 2025: 0, 2026: 1}
    assert assessed[2026][0].tax_due == Decimal("150")


def test_tax_below_the_minimum_shows_in_a_year_without_results() -> None:
    # 40 * 15% = 6.00 < 10: carried through 2025 and added to 2026: 6 + 100 * 15% = 21.
    assessed = assess_years(
        [realized(date(2024, 12, 10), "40"), realized(date(2026, 1, 12), "100")], 2026
    )
    assert {m.carryover for m in assessed[2025]} == {Decimal("6.00")}
    darf = assessed[2026][0].darf
    assert darf is not None
    assert darf.amount == Decimal("21.00")


def test_year_before_every_result_is_empty() -> None:
    assert assess_years([realized(date(2026, 1, 12), "100")], 2024) == {2024: []}


@pytest.mark.parametrize("day", [date(2026, 6, 30), date(2025, 2, 3)])
def test_result_up_to_the_loss_date_is_refused(day: date) -> None:
    losses = [prior(date(2026, 6, 30), LossBucket.COMMON, "400")]
    with pytest.raises(UnsupportedOperationError, match=r"COMUM em 2026-06-30.*duas vezes"):
        assess_years([realized(day, "100")], 2026, losses)


def test_two_balances_for_a_bucket_are_refused() -> None:
    losses = [
        prior(date(2025, 12, 31), LossBucket.FII, "1"),
        prior(date(2026, 1, 31), LossBucket.FII, "1"),
    ]
    with pytest.raises(UnsupportedOperationError, match="mais de um saldo"):
        assess_years([], 2026, losses)


# --- web and CLI


def run_cli(capsys: pytest.CaptureFixture[str], *args: str) -> dict[str, Any]:
    assert main(["--sem-aviso", *args, "--formato", "json"]) == EXIT_OK
    report: dict[str, Any] = json.loads(capsys.readouterr().out)
    return report


def test_web_and_cli_agree_with_prior_losses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # BOVA11 100 @ 100 at 30/06/2024, stated common loss 1,000.
    # Aug 2024: sell 20 @ 120: 2,400 - 2,000 = 400 -> loss left 600.
    # 2025: nothing. Mar 2026: sell 80 @ 130: 10,400 - 8,000 = 2,400 - 600 = 1,800 * 15% = 270.
    path = tmp_path / "ops.csv"
    path.write_text(
        HEADER + "2024-06-30;saldo_inicial;BOVA11;100;100;;;\n"
        "2024-06-30;prejuizo_anterior;COMUM;;1.000,00;;;\n"
        "2024-08-05;venda;BOVA11;20;120;;;\n"
        "2026-03-02;venda;BOVA11;80;130;;;\n",
        encoding="cp1252",
    )
    web = analyze_files([("ops.csv", path.read_bytes())], date(2026, 12, 25))
    assert web["anos"] == [2024, 2025, 2026]
    assert Decimal(web["mensal"]["2024"][0]["loss_balances"]["comum"]) == Decimal("600")
    assert web["mensal"]["2026"][0]["darf"]["amount"] == "270.00"
    for year in ("2024", "2026"):
        monthly = run_cli(capsys, "mensal", str(path), "--ano", year)
        assert monthly["meses"] == web["mensal"][year]
        report = run_cli(capsys, "anual", str(path), "--ano", year)
        assert report["monthly_table"] == web["mensal"][year]
        assert report["assets"] == web["anual"][year]["assets"]


def test_cli_reports_the_refusal(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    load(
        tmp_path,
        "2026-01-05;compra;BOVA11;10;100;;;",
        "2026-02-02;venda;BOVA11;10;110;;;",
        "2026-02-28;prejuizo_anterior;COMUM;;500;;;",
    )
    assert main(["--sem-aviso", "mensal", str(tmp_path / "ops.csv")]) == EXIT_ERROR
    assert "prejuízo anterior COMUM em 2026-02-28" in capsys.readouterr().err
