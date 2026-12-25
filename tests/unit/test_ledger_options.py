"""Options from the CSV to the monthly and annual results."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import main
from b3_ir.domain.annual import build_annual_report
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import Category
from b3_ir.inputs import Inputs, load_inputs
from b3_ir.web.analysis import analyze_files

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;novo_ticker\n"


def load(tmp_path: Path, *rows: str) -> Inputs:
    path = tmp_path / "operacoes.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return load_inputs([path])


def test_covered_call_exercised(tmp_path: Path) -> None:
    # Shares cost 100 x 25 = 2500. Premium 100 x 2 - 5 = 195; exercise fee 3.
    # 3000 + 195 - 3 - 2500 = 692, taxed in January although sales are under R$ 20 mil.
    # 692 x 15% = 103.80
    inputs = load(
        tmp_path,
        "2026-01-05;compra;PETR4;100;25;0;0;",
        "2026-01-06;venda;PETRA30;100;2;5;0;",
        "2026-01-16;exercicio;PETRA30;100;30;3;;PETR4",
    )
    assert inputs.unsupported == []
    ledger = build_ledger(inputs.classified(), inputs.events)
    assert [r.result for r in ledger.realized] == [Decimal("692")]
    january = assess_years(ledger.realized, 2026)[2026][0]
    assert january.exempt == Decimal(0)
    assert january.tax_due == Decimal("103.80")
    assert ledger.open_positions() == []


def test_expiry_in_a_year_without_trades(tmp_path: Path) -> None:
    # Loss of 100 x 1.50 + 2 = 152, on the expiry date.
    rows = ("2025-12-10;compra;PETRA30;100;1,50;2;0;", "2026-01-16;vencimento;PETRA30;100;;;;")
    inputs = load(tmp_path, *rows)
    operations = inputs.classified()
    held = build_annual_report(operations, inputs.events, [], 2025)
    (asset,) = held.assets
    assert (asset.ticker, asset.cost) == ("PETRA30", Decimal("152"))
    after = build_annual_report(operations, inputs.events, [], 2026)
    assert after.assets[0].cost == Decimal(0)

    upload = ("a/op.csv", (HEADER + "\n".join(rows)).encode())
    result = analyze_files([upload], date(2026, 12, 25))
    assert result["anos"] == [2025, 2026]
    january = result["mensal"]["2026"][0]["results"]
    assert Decimal(january[Category.OPTION_SWING.value]) == Decimal("-152")
    assert "prejuízo de R$ 152,00" in result["explicacoes"]["2026-01"]


def test_option_loss_offsets_share_gain(tmp_path: Path) -> None:
    # Option: -(100 x 2) = -200. ETF: 100 x 15 - 100 x 10 = 500. (500 - 200) x 15% = 45
    inputs = load(
        tmp_path,
        "2026-01-05;compra;PETRA30;100;2;0;0;",
        "2026-01-05;compra;BOVA11;100;10;0;0;",
        "2026-01-16;vencimento;PETRA30;100;;;;",
        "2026-01-20;venda;BOVA11;100;15;0;0;",
    )
    ledger = build_ledger(inputs.classified(), inputs.events)
    assert assess_years(ledger.realized, 2026)[2026][0].tax_due == Decimal("45")


def test_exercise_on_an_unknown_underlying_refuses_the_option(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2026-01-05;compra;IBOVA120;1;2;0;0;",
        "2026-01-05;compra;PETR4;100;25;0;0;",
        "2026-01-16;exercicio;IBOVA120;1;120000;;;IBOV",
    )
    assert [op.ticker for op in inputs.operations] == ["PETR4"]
    assert any("exercício de opção com IBOV" in item for item in inputs.unsupported)


def test_opening_position_of_an_option_refuses_the_series(tmp_path: Path) -> None:
    inputs = load(
        tmp_path,
        "2025-12-31;saldo_inicial;PETRA30;100;2;;;",
        "2026-01-05;venda;PETRA30;100;3;0;0;",
    )
    assert inputs.operations == []
    assert "não se aplica a opção" in inputs.unsupported[0]


def test_open_series_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    load(tmp_path, "2026-01-05;venda;PETRA30;100;2;0;0;")
    assert main(["posicoes", str(tmp_path / "operacoes.csv"), "--formato", "json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["posicoes"] == []  # the writer owes the options, does not own them
    assert "lançador" in output["avisos"][0]


def test_explain_uses_prior_losses_and_options(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Written option expires: 100 x 5 = 500 gain. Prior loss 200: (500 - 200) x 15% = 45.
    load(
        tmp_path,
        "2025-12-31;prejuizo_anterior;COMUM;;200;;;",
        "2026-01-05;venda;PETRA30;100;5;0;0,02;",
        "2026-01-16;vencimento;PETRA30;100;;;;",
    )
    path = str(tmp_path / "operacoes.csv")
    main(["explicar", "2026-01", path])
    text = capsys.readouterr().out
    assert "prêmio recebido de R$ 500,00" in text
    assert "só com IRRF de R$ 0,02; sem resultado ainda" in text
    assert "R$ 200,00 no início, R$ 200,00 usados" in text
    assert "Imposto: 15% de R$ 300,00 = R$ 45,00" in text
    assert "IN RFB 1.585/2015, art. 60" in text


def test_simulation_sells_shares_received_in_an_exercise(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Cost 100 x 30 + 200 = 3200. Sale of 100 x 300 = 30000, above R$ 20 mil.
    # (30000 - 3200 - 800 of prior loss) x 15% = 3900
    load(
        tmp_path,
        "2025-12-31;prejuizo_anterior;COMUM;;800;;;",
        "2026-01-05;compra;PETRA30;100;2;0;0;",
        "2026-01-16;exercicio;PETRA30;100;30;0;;PETR4",
    )
    args = ["simular", str(tmp_path / "operacoes.csv"), "--vender", "PETR4:100:300"]
    main([*args, "--data", "2026-02-02", "--formato", "json"])
    simulation = json.loads(capsys.readouterr().out)["simulacao"]
    assert Decimal(simulation["tax_difference"]) == Decimal("3900")
    assert main([*args, "--data", "2026-01-10"]) == 1  # before the exercise
