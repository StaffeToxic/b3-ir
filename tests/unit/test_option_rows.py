from datetime import date
from decimal import Decimal

import pytest

from b3_ir.domain.models import OptionEvent, OptionEventKind
from b3_ir.parsers.option_rows import parse_option_row

DAY = date(2026, 1, 16)


def row(**values: str) -> dict[str, str]:
    base = {
        "data": "2026-01-16",
        "tipo": "exercicio",
        "ticker": "PETRA30",
        "quantidade": "100",
        "preco": "30,50",
        "custos": "",
        "irrf": "",
        "novo_ticker": "PETR4",
    }
    return base | values


def test_exercise_row() -> None:
    assert parse_option_row(row(), DAY, "ops.csv#linha2") == OptionEvent(
        DAY,
        "PETRA30",
        OptionEventKind.EXERCISE,
        Decimal("100"),
        Decimal("30.50"),
        "PETR4",
        "ops.csv#linha2",
    )


def test_expiry_row_without_optional_columns() -> None:
    minimal = {"tipo": "Vencimento", "ticker": "petrm30", "quantidade": "1.000,0"}
    event = parse_option_row(minimal, DAY, "x")
    assert (event.kind, event.ticker) == (OptionEventKind.EXPIRY, "PETRM30")
    assert event.quantity == Decimal("1000")
    assert event.strike is None
    assert event.underlying is None


def test_accented_kind_and_zero_amounts_are_accepted() -> None:
    event = parse_option_row(row(tipo="exercício", custos="0,00", irrf="0"), DAY, "x")
    assert event.kind is OptionEventKind.EXERCISE


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"tipo": "compra"}, "tipo desconhecido"),
        ({"ticker": "PETR4"}, "código de opção"),
        ({"quantidade": ""}, "quantidade: valor obrigatório"),
        ({"quantidade": "abc"}, "quantidade: número inválido"),
        ({"quantidade": "NaN"}, "quantidade: número inválido"),
        ({"quantidade": "0"}, "positiva"),
        ({"preco": ""}, "preco: valor obrigatório"),
        ({"preco": "0"}, "positivo"),
        ({"novo_ticker": ""}, "novo_ticker"),
        ({"tipo": "vencimento", "preco": "", "custos": "1"}, "custos deve ficar vazio"),
        ({"irrf": "1"}, "irrf deve ficar vazio"),
        ({"tipo": "vencimento", "preco": "2"}, "preco deve ficar vazio"),
    ],
)
def test_bad_rows(changes: dict[str, str], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_option_row(row(**changes), DAY, "x")
