"""Crypto and investments abroad in the package and in the reminders (specs/015)."""

import io
import zipfile
from datetime import date, datetime, tzinfo
from pathlib import Path
from typing import Any

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_INCOMPLETE, EXIT_OK, main
from b3_ir.commands import ano, declaracao
from b3_ir.errors import B3IRError
from b3_ir.own_files import load_overview
from b3_ir.report import csv_out
from b3_ir.report.calendar import darf_calendar
from b3_ir.report.package import build_package
from b3_ir.web.analysis import analyze_files, package_files

TODAY = date(2026, 7, 10)
B3 = (
    "data;tipo;ticker;quantidade;preco\n"
    "2026-01-05;compra;BOVA11;100;100,00\n"
    "2026-06-02;venda;BOVA11;100;110,00\n"
)
CRYPTO_HEADER = "data;tipo;ativo;quantidade;valor;taxas;local;novo_ativo;nova_quantidade\n"
CRYPTO = CRYPTO_HEADER + (
    "2026-01-12;compra;BTC;1;100000,00;0;brasil;;\n2026-06-15;venda;BTC;0,4;60000,00;0;brasil;;\n"
)
FOREIGN_HEADER = "data;tipo;ativo;quantidade;preco;valor;moeda;custos;cotacao_venda\n"
FOREIGN = FOREIGN_HEADER + (
    "2025-02-10;compra;ACME;10;100,00;;USD;1,00;5,00\n2025-08-20;venda;ACME;4;150,00;;USD;;6,00\n"
)
CRYPTO_FILES = {"cripto.txt", "cripto_meses.csv", "cripto_carteira.csv"}
FOREIGN_FILES = {"exterior.txt", "exterior_linhas.csv", "exterior_bens.csv"}
Uploads = list[tuple[str, bytes]]


class Clock(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> Any:
        return cls(TODAY.year, TODAY.month, TODAY.day, 12, tzinfo=tz)


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ano, "datetime", Clock)
    monkeypatch.setattr(declaracao, "datetime", Clock)


def uploads(**files: str) -> Uploads:
    return [(f"{name}.csv", content.encode()) for name, content in files.items()]


def saved(folder: Path, files: Uploads) -> list[str]:
    for name, content in files:
        (folder / name).write_bytes(content)
    return [str(folder / name) for name, _ in files]


def texts(package: bytes) -> dict[str, str]:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        return {
            Path(name).name: archive.read(name).decode("utf-8-sig").replace("\r\n", "\n")
            for name in archive.namelist()
        }


def test_only_crypto_by_hand() -> None:
    # Cost of 0.4 BTC: 100,000 x 0.4 = 40,000. Gain: 60,000 - 40,000 = 20,000.
    # 60,000 > 35,000: taxed, 20,000 x 15% = 3,000. Left: 0.6 BTC, cost 60,000.
    files = texts(package_files(uploads(c=CRYPTO), 2026, TODAY))
    assert files.keys() >= CRYPTO_FILES
    assert not files.keys() & FOREIGN_FILES
    assert files["cripto_meses.csv"].splitlines()[1] == (
        "2026-06;60000,00;20000,00;0,00;0,00;20000,00;3000,00;3000,00;1897;31/07/2026;"
    )
    assert files["cripto_carteira.csv"].splitlines()[1] == (
        "BTC;0,6;60000,00;até agora;08;01;declarar"
    )
    assert "DARF 1897: R$ 3.000,00" in files["cripto.txt"]
    assert all(f"\n{name}: " in files["LEIA-ME.txt"] for name in CRYPTO_FILES)
    assert files["calculo_mensal.txt"] == "Nenhuma venda na B3 em 2026.\n"


def test_only_foreign_by_hand() -> None:
    # Purchase: 1,000 x 5 = 5,000. Sale: 600 x 6 = 3,600; cost of 4 = 2,000; gain 1,600.
    # Left: 6 shares, 3,000. Tax: 1,600 x 15% = 240.
    files = texts(package_files(uploads(e=FOREIGN), 2025, TODAY))
    assert files.keys() >= FOREIGN_FILES
    assert not files.keys() & CRYPTO_FILES
    assert files["exterior_linhas.csv"].splitlines()[2] == (
        "20/08/2025;venda;ACME;USD;600;6;3600,00;2000,00;1600,00;0,00;e.csv#linha3"
    )
    assert files["exterior_bens.csv"].splitlines()[1] == (
        "ACME;USD;6;0,00;3000,00;0,00;1600,00;1600,00;0,00;0,00"
    )
    assert "R$ 240,00" in files["exterior.txt"]
    assert all(f"\n{name}: " in files["LEIA-ME.txt"] for name in FOREIGN_FILES)
    # The brokerage is a rule without confirmation: the accountant must see it.
    for name in ("exterior.txt", "conferencia.csv", "relatorio.html"):
        assert "UNVERIFIED: corretagem" in files[name]
    assert (
        "Todas as regras usadas têm fonte confirmada (operações na B3)"
        in (files["conferencia.csv"])
    )


def test_with_the_exchange_files_only_adds() -> None:
    crypto = CRYPTO.replace("2026-01-12", "2025-01-12")  # held at 31/12/2025 too
    both = uploads(o=B3.replace("2026-01-05", "2025-01-06"), c=crypto, e=FOREIGN)
    alone = texts(package_files(both[:1], 2025, TODAY))
    files = texts(package_files(both, 2025, TODAY))
    # No sale of crypto in 2025: no table of months.
    assert files.keys() - alone.keys() == {*CRYPTO_FILES, *FOREIGN_FILES} - {"cripto_meses.csv"}
    same = alone.keys() - {
        "LEIA-ME.txt",
        "conferencia.csv",
        "relatorio.html",
        "calculo_mensal.txt",
    }
    assert {name: files[name] for name in same} == {name: alone[name] for name in same}


def test_without_these_files_nothing_changes(tmp_path: Path) -> None:
    overview, own = load_overview(saved(tmp_path, uploads(o=B3)), TODAY)
    package = texts(build_package(overview, 2026, own))
    assert package == texts(build_package(overview, 2026))
    assert not package.keys() & (CRYPTO_FILES | FOREIGN_FILES)
    assert "conta própria" not in package["LEIA-ME.txt"]
    assert "operações na B3" not in package["conferencia.csv"]
    calendar = darf_calendar(overview.darfs, TODAY, own.crypto_months)
    assert calendar == darf_calendar(overview.darfs, TODAY)
    assert calendar.count("BEGIN:VEVENT") == 1


def test_crypto_past_due_is_to_be_checked() -> None:
    files = texts(package_files(uploads(c=CRYPTO), 2026, date(2026, 8, 3)))
    assert (
        "DARF 1897 de 2026-06 venceu em 31/07/2026: confira se foi pago"
        in (files["conferencia.csv"])
    )


@pytest.mark.parametrize(
    ("broken", "reason"),
    [
        ({"c": CRYPTO_HEADER + "2026-01-12;staking;BTC;1;10;0;brasil;;\n"}, "tipo não calculado"),
        ({"c": CRYPTO.replace("0;brasil", "0;exterior")}, "exterior"),
        ({"e": FOREIGN_HEADER + "2025-02-10;nada;ACME;1;1;;USD;;5\n"}, "tipo desconhecido"),
        ({"e": FOREIGN_HEADER + "2025-02-10;venda;ACME;1;1;;USD;;5\n"}, "saldo_inicial"),
    ],
)
def test_broken_file_is_shown_and_incomplete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], broken: dict[str, str], reason: str
) -> None:
    files = uploads(o=B3, **broken)
    paths = saved(tmp_path, files)
    package, calendar = tmp_path / "p.zip", tmp_path / "d.ics"
    command = ["--sem-aviso", "pacote", *paths, "--ano", "2026", "--saida", str(package)]
    assert main(command) == EXIT_INCOMPLETE
    assert reason in capsys.readouterr().err
    lines = texts(package.read_bytes())["conferencia.csv"].splitlines()
    refused = [line for line in lines if reason in line]
    assert refused
    assert all(line.startswith("Resolver;Itens fora do cálculo") for line in refused)
    assert main(["--sem-aviso", "calendario", *paths, "--saida", str(calendar)]) == EXIT_INCOMPLETE
    assert reason in capsys.readouterr().err
    assert "DARF 6015" in calendar.read_text(encoding="utf-8")
    page = texts(package_files(files, 2026, TODAY))
    assert reason in page["conferencia.csv"]


def test_nothing_left_for_the_year_has_the_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = uploads(c=CRYPTO_HEADER + "2026-01-12;staking;BTC;1;10;0;brasil;;\n")
    with pytest.raises(B3IRError, match=r"não há dados de 2026; c\.csv: .*tipo não calculado"):
        package_files(broken, 2026, TODAY)
    command = ["pacote", *saved(tmp_path, broken), "--ano", "2026"]
    assert main([*command, "--saida", str(tmp_path / "p.zip")]) == EXIT_ERROR
    assert "tipo não calculado" in capsys.readouterr().err


def test_reminders_by_hand(tmp_path: Path) -> None:
    # B3: gain of 1,000 on an ETF x 15% = 150, code 6015. Crypto of June: code 1897.
    files = uploads(o=B3, c=CRYPTO, e=FOREIGN)
    target = tmp_path / "d.ics"
    command = ["--sem-aviso", "calendario", *saved(tmp_path, files), "--saida", str(target)]
    assert main(command) == EXIT_OK
    content = target.read_bytes().decode()
    assert content == analyze_files(files, TODAY)["calendario"]
    assert content.count("BEGIN:VEVENT") == 2  # nothing for the investments abroad
    assert content.count("DTSTART;VALUE=DATE:20260731") == 2
    assert "SUMMARY:Pagar DARF 6015 de 06/2026\r\n" in content
    assert "SUMMARY:Pagar DARF 1897 de 06/2026 (criptoativos)\r\n" in content
    assert "UID:darf-1897-2026-06@b3-ir\r\n" in content
    assert "3000" not in content
    assert all(len(line.encode()) <= 75 for line in content.split("\r\n"))


def test_reminder_of_the_old_code_says_what_is_not_confirmed() -> None:
    # Sales of April 2026: code 4600, due on 29/05/2026, flagged in specs/012.
    # Everything is sold at once, so the average cost raises no doubt.
    april = CRYPTO.replace("2026-06-15;venda;BTC;0,4", "2026-04-15;venda;BTC;1").replace(
        "60000,00", "160000,00"
    )
    on_time = analyze_files(uploads(c=april), date(2026, 5, 29))["calendario"]
    text = on_time.replace("\r\n ", "")
    assert "SUMMARY:Pagar DARF 4600 de 04/2026 (criptoativos)" in text
    assert "DTSTART;VALUE=DATE:20260529" in text
    assert "UNVERIFIED: este mês usa regra não confirmada" in text
    assert "R$" not in text
    assert analyze_files(uploads(c=april), date(2026, 5, 30))["calendario"] == ""


def test_the_command_and_the_page_give_the_same_package(tmp_path: Path) -> None:
    files = uploads(o=B3, c=CRYPTO, e=FOREIGN)
    folder = tmp_path / "upload"
    folder.mkdir()
    saved(folder, files)
    target = tmp_path / "p.zip"
    command = ["--sem-aviso", "pacote", str(folder), "--ano", "2025", "--saida", str(target)]
    assert main(command) == EXIT_OK
    assert texts(target.read_bytes()) == texts(package_files(files, 2025, TODAY))


def test_other_commands_do_not_take_these_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = saved(tmp_path, uploads(o=B3, c=CRYPTO))
    assert main(["--sem-aviso", "mensal", *paths]) == EXIT_INCOMPLETE
    assert "c.csv" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("cell", "written"),
    [
        ("=1+1", "'=1+1"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("-A1", "'-A1"),
        ("-1.234,56", "-1.234,56"),
        ("PETR4", "PETR4"),
        ("", ""),
    ],
)
def test_no_cell_is_a_formula(cell: str, written: str, tmp_path: Path) -> None:
    csv_out._write(tmp_path / "x.csv", ["a", "b"], [["z", cell]])
    assert (tmp_path / "x.csv").read_text(encoding="utf-8-sig").splitlines()[1] == f"z;{written}"
