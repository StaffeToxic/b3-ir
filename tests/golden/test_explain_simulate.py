"""`explicar` and `simular` on examples/operacoes.csv.

The hand calculation of each month is in test_example_year.py.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_OK, main

EXAMPLE = str(Path(__file__).resolve().parents[2] / "examples" / "operacoes.csv")


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(["--sem-aviso", *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_explain_may_text(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "explicar", "2026-05", EXAMPLE)
    assert code == EXIT_OK
    assert "vendeu por R$ 31.500,00, custo de R$ 31.010,00: lucro de R$ 490,00" in out
    assert "Imposto: 20% de R$ 490,00 = R$ 98,00" in out
    assert "Imposto R$ 98,00 - IRRF R$ 6,19 = R$ 91,81" in out
    assert "DARF 6015: R$ 91,81, vence em 30/06/2026" in out
    assert "Fonte: Lei 11.033/2004, art. 2º, I; IN RFB 1.585/2015, art. 65, § 11, I" in out
    assert "UNVERIFIED" not in out


def test_explain_may_json(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "explicar", "2026-05", EXAMPLE, "--formato", "json")
    assert code == EXIT_OK
    report = json.loads(out)
    steps = report["explicacao"]
    assert report["mes"] == "2026-05"
    assert steps["payment"]["darf"]["amount"] == "91.81"
    assert Decimal(steps["irrf"]["opening"]) == Decimal("3.04")
    day_trade = next(b for b in steps["buckets"] if b["bucket"] == "day_trade")
    assert Decimal(day_trade["tax"]) == Decimal("98")
    assert day_trade["rules"][0]["id"] == "day_trade_rate"
    assert day_trade["rules"][0]["verified"] is True


def test_explain_month_without_sales(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "explicar", "2026-04", EXAMPLE)
    assert code == EXIT_OK
    assert "Não houve vendas em abril de 2026" in out


@pytest.mark.parametrize("month", ["2026-13", "05/2026", "2026-5", "0000-01"])
def test_explain_invalid_month(month: str, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "explicar", month, EXAMPLE)
    assert code == EXIT_ERROR
    assert "use AAAA-MM" in err


def test_simulate_json(capsys: pytest.CaptureFixture[str]) -> None:
    # 60 ITSA4 @ 38.50 = 2,310; June stock sales 8,400 + 2,310 = 10,710 -> 9,290 left.
    # Gain 2,310 - 573 - 1 = 1,736, exempt with June's 2,667 = 4,403.
    code, out, _ = run(
        capsys, "simular", EXAMPLE, "--vender", "itsa4:60:38,50", "--data", "2026-06-20",
        "--custos", "1,00", "--formato", "json",
    )  # fmt: skip
    assert code == EXIT_OK
    simulation = json.loads(out)["simulacao"]
    assert Decimal(simulation["tax_difference"]) == 0
    assert Decimal(simulation["exemption"]["remaining"]) == Decimal("9290")
    assert Decimal(simulation["after"]["exemption"]["exempt"]) == Decimal("4403")


def test_simulate_crossing_text(capsys: pytest.CaptureFixture[str]) -> None:
    # 60 ITSA4 @ 200 = 12,000; stock sales 20,400 > 20,000. Common result: ITSA4 2,667 +
    # 11,427 (12,000 - 573) + BOVA11 994 = 15,088; - loss 4,020 = 11,068; 15% = 1,660.20;
    # IRRF 1.07 -> 1,659.13.
    code, out, _ = run(
        capsys, "simular", EXAMPLE, "--vender", "ITSA4:60:200", "--data", "2026-06-20"
    )
    assert code == EXIT_OK
    assert "passam do limite" in out
    assert "R$ 1.659,13" in out
    assert "estimativa" in out


def test_simulate_defaults_to_today(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "simular", EXAMPLE, "--vender", "ITSA4:1:10")
    assert code == EXIT_OK
    assert "Simulação de venda em" in out


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--vender", "ITSA4:61:14"], "posição"),
        (["--vender", "ITSA4:1:14", "--data", "2026-06-09"], "anterior à última operação"),
        (["--vender", "ITSA4:1:14", "--data", "ontem"], "data inválida"),
        (["--vender", "ITSA4:1"], "venda inválida"),
        (["--vender", "ITSA4:1.000:14"], "quantidade inválida"),
        (["--vender", "ITSA4:1:abc"], "preço inválido"),
        (["--vender", "ITSA4:1:0"], "preço deve ser positivo"),
        (["--vender", "ITSA4:1:14", "--custos", "x"], "custo inválido"),
        (["--vender", "XYZ:1:14"], "não suportado"),
    ],
)
def test_simulate_errors(args: list[str], message: str, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "simular", EXAMPLE, *args)
    assert code == EXIT_ERROR
    assert message in err
