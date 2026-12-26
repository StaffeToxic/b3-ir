"""From the CSV of investments abroad to the command; made-up data, real PTAX rates."""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest

from b3_ir.cli import main
from b3_ir.domain.foreign import ForeignKind
from b3_ir.errors import B3IRError, ParseError
from b3_ir.foreign import foreign_report, foreign_years, load_foreign
from b3_ir.foreign_rules import FOREIGN_RULES
from b3_ir.ptax import load_ptax
from b3_ir.report.foreign_text import foreign_report_text

D = Decimal
EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "exterior.csv"
HEADER = "data;tipo;ativo;quantidade;preco;valor;moeda;imposto;pais;abater;custos;liquidacao"


def write(tmp_path: Path, *lines: str, header: str = HEADER) -> Path:
    path = tmp_path / "exterior.csv"
    path.write_text("\n".join([header, *lines]), encoding="utf-8")
    return path


def test_ptax_has_the_rates_published_by_receita() -> None:
    # P&R IRPF 2026, pergunta 469: 5.3010 on 18/09/2025 and 5.5024 on 31/12/2025, for selling.
    rates = load_ptax()
    assert rates[("USD", date(2025, 9, 18))].selling == D("5.3010")
    assert rates[("USD", date(2025, 12, 31))].selling == D("5.5024")


def test_ptax_table_is_complete_and_sane() -> None:
    rates = load_ptax()
    for currency in ("USD", "EUR", "GBP"):
        days = sorted(day for code, day in rates if code == currency)
        assert days[0] == date(2024, 1, 2)
        assert all(day.weekday() < 5 for day in days)
        gaps = [later - earlier for earlier, later in pairwise(days)]
        assert max(gaps) <= timedelta(days=6)
    assert all(0 < item.buying < item.selling for item in rates.values())


def test_example_by_hand() -> None:
    # PTAX, selling: 10/02 5.7808 | 12/03 5.8268 | 15/05 5.6328 | 21/08 5.4828 | 30/09 5.3186.
    # AAPL: cost 2,300 x 5.7808 = 13,295.84; 4 of 10 = 5,318.336; sale 1,040 x 5.4828 = 5,702.112;
    #   gain 383.776; dividend 2.60 x 5.6328 = 14.64528; result 398.42; cost left 7,977.50.
    # Account: 12 x 5.3186 = 63.82. Year: 398.42 + 63.82 = 462.24; 15% = 69.336 -> 69.34.
    # Paid abroad: 0.78 x 5.6322 (buying) = 4.39; limit 15% of 14.64528 = 2.20; due 67.14.
    result = foreign_report([EXAMPLE], 2025, date(2026, 12, 26))
    assert (result.result, result.tax) == (D("462.24"), D("69.34"))
    assert (result.foreign_tax, result.foreign_tax_credit) == (D("4.39"), D("2.20"))
    assert result.tax_due == D("67.14")
    by_name = {item.asset: item for item in result.assets}
    assert by_name["AAPL"].cost == D("7977.50")
    assert by_name["VOO"].cost == D("11886.67")  # 2,040 x 5.8268 = 11,886.672


def test_every_foreign_rule_has_source_and_is_from_2024() -> None:
    assert len({rule.id for rule in FOREIGN_RULES}) == len(FOREIGN_RULES)
    for rule in FOREIGN_RULES:
        assert rule.source.strip()
        assert rule.description.strip()
        assert rule.valid_from == date(2024, 1, 1)


def test_accents_dates_and_commas(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "10/02/2025,Compra,aapl,2,100.50,,usd,1.5",
        header="data,tipo,ativo,quantidade,preço,valor,moeda,custos",
    )
    (row,) = load_foreign([path])
    assert (row.kind, row.asset, row.currency) == (ForeignKind.BUY, "AAPL", "USD")
    assert (row.amount, row.costs) == (D("201.00"), D("1.5"))


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("2025-02-10;spinoff;A;1;1;;USD;;;;;", "tipo desconhecido"),
        ("2025-02-10;compra;A;1;1;5;USD;;;;;", "não usa a coluna valor"),
        ("2025-02-10;compra;A;1;1;;USD;3;EUA;;;", "não usa a coluna imposto, pais"),
        ("2025-02-10;dividendo;A;;;5;USD;1;;;;", "informe o país"),
        ("2025-02-10;dividendo;A;;;5;USD;1;EUA;talvez;;", "sim, nao ou vazio"),
        ("2025-02-10;dividendo;A;;;1.000;USD;;;;;", "número ambíguo"),
        ("2025-02-30;juros;A;;;5;USD;;;;;", "data inválida"),
        ("2025-02-10;compra;A;1;;;USD;;;;;", "valor obrigatório vazio"),
        ("2025-02-10;juros;A;;;5;USD;;;;;;sobra", "mais valores que colunas"),
        ('2025-02-10;juros;"A;;;5;USD;;;;;', "aspas"),
    ],
)
def test_bad_lines_name_the_line(tmp_path: Path, line: str, message: str) -> None:
    with pytest.raises(ParseError, match=message) as error:
        load_foreign([write(tmp_path, line)])
    assert "linha" in str(error.value)


def test_bad_headers(tmp_path: Path) -> None:
    with pytest.raises(ParseError, match="não o da B3"):
        load_foreign([write(tmp_path, header="data;tipo;ticker;quantidade;preco")])
    with pytest.raises(ParseError, match="colunas desconhecidas: cotacao"):
        load_foreign([write(tmp_path, header="data;tipo;ativo;moeda;cotacao")])
    with pytest.raises(ParseError, match="colunas repetidas"):
        load_foreign([write(tmp_path, header="data;tipo;ativo;moeda;moeda")])
    with pytest.raises(ParseError, match="não encontrado"):
        load_foreign([tmp_path / "nada.csv"])
    with pytest.raises(ParseError, match="arquivo CSV"):
        load_foreign([tmp_path / "nota.pdf"])
    with pytest.raises(B3IRError, match="nenhuma linha"):
        load_foreign([write(tmp_path)])


def test_same_file_twice_is_refused(tmp_path: Path) -> None:
    copy = tmp_path / "copia.csv"
    copy.write_bytes(EXAMPLE.read_bytes())
    with pytest.raises(B3IRError, match="é igual a"):
        load_foreign([EXAMPLE, copy])


def test_years_offered(tmp_path: Path) -> None:
    today = date(2026, 12, 26)
    assert foreign_years(load_foreign([EXAMPLE]), today) == [2025]
    stated = write(
        tmp_path,
        "2024-12-31;saldo_inicial;A;1;;500;;;;;;",
        "2026-02-10;juros;A;;;5;USD;;;;;",
    )
    assert foreign_years(load_foreign([stated]), today) == [2025, 2026]


def test_holiday_is_refused_with_the_column_to_fill(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 20/11/2025 is a holiday in Brazil only: New York was open.
    path = write(tmp_path, "2025-11-20;compra;A;1;1;;USD;;;;;")
    assert main(["--sem-aviso", "exterior", str(path), "--ano", "2025"]) == 1
    message = capsys.readouterr().err
    assert "não há cotação do Banco Central para USD em 20/11/2025" in message
    assert "cotacao_venda" in message


def test_command_text_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--sem-aviso", "exterior", str(EXAMPLE), "--ano", "2025"]) in (0, 3)
    text = capsys.readouterr().out
    for expected in (
        "Investimentos no exterior, 2025 (declaração de 2026)",
        "[Rendimento ou Perda]",
        "[Imposto Pago Exterior]",
        "não há DARF mensal",
        "dinheiro parado em conta sem rendimento",
    ):
        assert expected in text
    code = main(["--sem-aviso", "exterior", str(EXAMPLE), "--ano", "2025", "--formato", "json"])
    assert code in (0, 3)
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"exterior", "campos", "campo_perdas", "fora_da_conta"}
    assert isinstance(data["exterior"]["tax_due"], str)


def test_text_names_the_field_of_prior_losses(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "2024-12-31;prejuizo_anterior;;;;300,00;;;;;;",
        "2025-06-02;juros;A;;;10;USD;;;;;",
    )
    text = foreign_report_text(foreign_report([path], 2025, date(2026, 12, 26)))
    assert "Possui perdas a compensar" in text
    assert "R$ 300,00" in text
