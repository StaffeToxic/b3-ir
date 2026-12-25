import json

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_INCOMPLETE, EXIT_OK, EXIT_USAGE, main


def run(*args: str) -> int:
    return main(["--sem-aviso", "darf", *args])


def test_text_shows_every_component(capsys: pytest.CaptureFixture[str]) -> None:
    # Same case as test_late_payment: 41 days, 13.53% and 2.22%; the cents are rounded by a
    # rule still UNVERIFIED, hence exit code 3.
    code = run("--valor", "91,81", "--vencimento", "2026-06-30", "--pagamento", "2026-08-10")
    assert code == EXIT_INCOMPLETE
    out = capsys.readouterr().out
    for piece in ("6015", "41 dia", "91,81", "12,42", "13,53%", "2,04", "2,22%", "106,27"):
        assert piece in out
    assert "Sicalc" in out
    assert "UNVERIFIED" in out


def test_json(capsys: pytest.CaptureFixture[str]) -> None:
    # 1000 x 0.33% = 3.30; 1% in July = 10.00
    args = ("--valor", "1.000,00", "--vencimento", "2026-06-30", "--pagamento", "2026-07-01")
    assert run(*args, "--formato", "json") == EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data["codigo_receita"] == "6015"
    assert (data["vencimento"], data["pagamento"]) == ("2026-06-30", "2026-07-01")
    assert data["acrescimos"] == {
        "principal": "1000.00",
        "days_late": 1,
        "fine_rate": "0.0033",
        "fine": "3.30",
        "interest_rate": "0.01",
        "interest": "10.00",
        "total": "1013.30",
        "warnings": [],
    }
    assert any("Sicalc" in note for note in data["avisos"])


def test_period_gives_the_due_date(capsys: pytest.CaptureFixture[str]) -> None:
    # May 2026 is due on the last business day of June: Tuesday, 30 June.
    assert run("--valor", "100", "--periodo", "2026-05", "--pagamento", "2026-06-30") == EXIT_OK
    out = capsys.readouterr().out
    assert "Vencimento: 30/06/2026" in out
    assert "no prazo" in out


def test_missing_selic_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    code = run("--valor", "100", "--periodo", "2026-05", "--pagamento", "2099-01-10")
    assert code == EXIT_ERROR
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "atualizar_selic.py" in captured.err


@pytest.mark.parametrize(
    "args",
    [
        ("--valor", "1.000", "--vencimento", "2026-06-30"),  # one, or one thousand?
        ("--valor", "0", "--vencimento", "2026-06-30"),
        ("--valor", "abc", "--vencimento", "2026-06-30"),
        ("--valor", "NaN", "--vencimento", "2026-06-30"),
        ("--valor", "10", "--vencimento", "30/06/2026"),
        ("--valor", "10", "--periodo", "2026-13"),
        ("--valor", "10", "--periodo", "2026-05", "--vencimento", "2026-06-30"),
        ("--valor", "10"),
    ],
)
def test_bad_arguments_are_usage_errors(
    args: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        run(*args, "--pagamento", "2026-08-10")
    assert exc.value.code == EXIT_USAGE
    assert capsys.readouterr().err
