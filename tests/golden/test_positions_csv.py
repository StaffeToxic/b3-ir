"""`posicoes --formato csv` on examples/operacoes.csv."""

from pathlib import Path

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_OK, main

EXAMPLE = str(Path(__file__).resolve().parents[2] / "examples" / "operacoes.csv")


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(["--sem-aviso", *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_positions_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(
        capsys, "posicoes", EXAMPLE, "--formato", "csv", "--saida", str(tmp_path / "saida")
    )
    assert code == EXIT_OK
    path = tmp_path / "saida" / "posicoes.csv"
    assert out.strip() == str(path)
    # 60 ITSA4 left at average price 9.55 = 573.00.
    assert path.read_bytes() == (
        b"\xef\xbb\xbfticker;classe;quantidade;preco_medio;custo_total\r\n"
        b"ITSA4;acao;60;9,55;573,00\r\n"
    )


def test_positions_csv_requires_output_folder(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "posicoes", EXAMPLE, "--formato", "csv")
    assert code == EXIT_ERROR
    assert "--saida" in err
