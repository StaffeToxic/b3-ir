from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.domain.models import (
    CapitalReturn,
    EventKind,
    LossBucket,
    OpeningPosition,
    PriorLoss,
    Side,
    TickerChange,
)
from b3_ir.errors import ParseError
from b3_ir.parsers.csv_ops import parse_operations_csv


def write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "ops.csv"
    path.write_text(content, encoding="utf-8")
    return path


def test_parses_operations_and_events(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "data;tipo;ticker;quantidade;preco;custos;irrf\n"
        "05/01/2026;compra;itsa4;1000;10,05;5,00;\n"
        "2026-02-10;venda;ITSA4;400;12.00;2;0,24\n"
        "2026-03-01;grupamento;ITSA4;100;;;\n"
        "2026-04-01;bonificacao;ITSA4;10;5,00;;\n"
        ";;;;;;\n",
    )
    result = parse_operations_csv(path)
    buy, sell = result.operations
    assert (buy.trade_date, buy.ticker, buy.side, buy.quantity, buy.unit_price) == (
        date(2026, 1, 5),
        "ITSA4",
        Side.BUY,
        Decimal("1000"),
        Decimal("10.05"),
    )
    assert (sell.costs, sell.irrf, sell.source) == (Decimal("2"), Decimal("0.24"), "ops.csv#linha3")
    reverse, bonus = result.events
    assert (reverse.kind, reverse.quantity_delta) == (EventKind.REVERSE_SPLIT, Decimal("-100"))
    assert (bonus.kind, bonus.bonus_unit_cost) == (EventKind.BONUS, Decimal("5.00"))


def test_comma_separated_file(tmp_path: Path) -> None:
    path = write(tmp_path, "data,tipo,ticker,quantidade,preco\n2026-01-05,compra,PETR4,10,30.5\n")
    assert parse_operations_csv(path).operations[0].unit_price == Decimal("30.5")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("data;tipo;ticker\n", "colunas ausentes"),
        ("", "colunas ausentes"),
        ("data;tipo;ticker;quantidade;preco\n2026-13-01;compra;PETR4;1;1\n", "linha 2"),
        ("data;tipo;ticker;quantidade;preco\n2026-01-01;troca;PETR4;1;1\n", "tipo desconhecido"),
        ("data;tipo;ticker;quantidade;preco\n2026-01-01;compra;PETR4;1;\n", "obrigatório"),
    ],
)
def test_invalid_files(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_operations_csv(write(tmp_path, content))


ACCENTED = "data;tipo;ticker;quantidade;preco\n01/04/2026;bonificação;ITSA4;10;5,00\n"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_reads_every_encoding_excel_saves(tmp_path: Path, encoding: str) -> None:
    path = tmp_path / "ops.csv"
    path.write_bytes(ACCENTED.encode(encoding))
    (bonus,) = parse_operations_csv(path).events
    assert (bonus.kind, bonus.bonus_unit_cost) == (EventKind.BONUS, Decimal("5.00"))


def test_unknown_encoding_is_a_parse_error(tmp_path: Path) -> None:
    path = tmp_path / "ops.csv"
    path.write_bytes(b"data;tipo\n\x81\xff")  # 0x81 is undefined in cp1252
    with pytest.raises(ParseError, match="codificação"):
        parse_operations_csv(path)


LEDGER_HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;novo_ticker\n"


def test_parses_ledger_rows(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        LEDGER_HEADER + "31/12/2025;saldo_inicial;itsa4;100;10,50;;;\n"
        "31/12/2025;prejuizo_anterior;day_trade;;1.234,56;;;\n"
        "2026-02-02;troca_ticker;VIIA3;50;;;;bhia3\n"
        "2026-03-02;restituicao_capital;ITSA4;;80,00;;;\n",
    )
    result = parse_operations_csv(path)
    assert result.events == [
        OpeningPosition(
            date(2025, 12, 31), "ITSA4", Decimal("100"), Decimal("10.50"), "ops.csv#linha2"
        ),
        TickerChange(date(2026, 2, 2), "VIIA3", "BHIA3", Decimal("50"), "ops.csv#linha4"),
        CapitalReturn(date(2026, 3, 2), "ITSA4", Decimal("80.00"), "ops.csv#linha5"),
    ]
    assert result.prior_losses == [
        PriorLoss(date(2025, 12, 31), LossBucket.DAY_TRADE, Decimal("1234.56"), "ops.csv#linha3")
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("2025-12-30;prejuizo_anterior;COMUM;;100;;;", "último dia de um mês"),
        ("2025-12-31;prejuizo_anterior;ACOES;;100;;;", "use COMUM, DAY_TRADE, FII, FIAGRO"),
        ("2025-12-31;prejuizo_anterior;COMUM;;-100;;;", "positivo"),
        ("2025-12-31;prejuizo_anterior;COMUM;3;100;;;", "quantidade; deixe-a vazia"),
        ("2025-12-31;saldo_inicial;ITSA4;;10;;;", "obrigatório"),
        ("2025-12-31;saldo_inicial;ITSA4;10;;;;", "obrigatório"),
        ("2025-12-31;saldo_inicial;ITSA4;10;10;5;;", "custos; deixe-a vazia"),
        ("2026-02-02;troca_ticker;VIIA3;50;;;;", "novo_ticker"),
        ("2026-02-02;troca_ticker;VIIA3;50;;;;VIIA3", "igual ao antigo"),
        # A per-share amount with a quantity would be read as the total.
        ("2026-02-02;restituicao_capital;ITSA4;100;0,50;;;", "quantidade; deixe-a vazia"),
        ("2026-02-02;troca_ticker;VIIA3;50;;;;BHIA3;x", "mais valores que colunas"),
    ],
)
def test_invalid_ledger_rows(tmp_path: Path, row: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_operations_csv(write(tmp_path, LEDGER_HEADER + row + "\n"))
