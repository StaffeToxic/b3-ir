"""Rows of Movimentação beyond events and income (specs/007). All rows are made up."""

import re
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import main
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import EventKind, IncomeKind, Side
from b3_ir.inputs import Inputs, load_inputs
from b3_ir.parsers.b3_statements import StatementParseResult, parse_b3_statement
from tests.unit.test_b3_statements import MOVEMENT_HEADER, xlsx

Row = list[object]


def row(way: str, day: str, movement: str, product: str, *numbers: object) -> Row:
    quantity, price, value = (*numbers, "-", "-", "-")[:3]
    return [way, day, movement, product, "CORRETORA X", quantity, price, value]


def read(tmp_path: Path, *rows: Row) -> StatementParseResult:
    return parse_b3_statement(xlsx(tmp_path, [MOVEMENT_HEADER, *rows]))


EXERCISED = "Direitos de Subscrição - Exercido"


@pytest.mark.parametrize(
    ("right", "asset"), [("ABCD12", "ABCD11"), ("ABCD1", "ABCD3"), ("ABCD2", "ABCD4")]
)
def test_exercised_subscription(tmp_path: Path, right: str, asset: str) -> None:
    result = read(tmp_path, row("Debito", "10/03/2026", EXERCISED, f"{right} - X", 4, 95.5, 382))
    (event,) = result.events
    assert (event.ticker, event.kind, event.date) == (
        asset,
        EventKind.SUBSCRIPTION,
        date(2026, 3, 10),
    )
    assert (event.quantity_delta, event.unit_cost) == (4, Decimal("95.5"))
    assert not result.unsupported


def test_price_from_the_total_and_both_sides_counted_once(tmp_path: Path) -> None:
    rows = [
        row(way, "10/03/2026", EXERCISED, "ABCD12", 4, "-", 382) for way in ("Debito", "Credito")
    ]
    (event,) = read(tmp_path, *rows).events
    assert event.unit_cost == Decimal("95.5")


@pytest.mark.parametrize(
    ("product", "numbers", "message"),
    [
        ("ABCD12", (4, "-", "-"), "sem o preço pago"),
        ("ABCD12", (4, 95.5, 95.5), "mas o extrato diz"),  # 382.00, not 95.50
        ("ABCD13", (4, 95.5, 382), "não sei qual ativo"),
        ("ABCD11", (4, 95.5, 382), "não sei qual ativo"),
    ],
)
def test_doubtful_subscription_is_refused(
    tmp_path: Path, product: str, numbers: tuple[object, ...], message: str
) -> None:
    result = read(tmp_path, row("Debito", "10/03/2026", EXERCISED, product, *numbers))
    assert result.events == []
    assert message in result.unsupported[0]


def test_steps_of_a_subscription_are_one_note(tmp_path: Path) -> None:
    result = read(
        tmp_path,
        row("Credito", "01/03/2026", "Direito de Subscrição", "ABCD12", 4),
        row("Credito", "02/03/2026", "Solicitação de Subscrição", "ABCD12", 4),
        row("Debito", "03/03/2026", "Direitos de Subscrição - Não Exercido", "ABCD12", 1),
        row("Credito", "04/03/2026", "Recibo de Subscrição", "ABCD13", 4),
        row("Debito", "05/03/2026", "Atualização", "ABCD13", 4),
    )
    assert not result.unsupported
    (note,) = result.warnings
    assert "ABCD12, ABCD13" in note


def test_sold_right_without_its_trade_is_refused(tmp_path: Path) -> None:
    sold = row("Debito", "01/03/2026", "Cessão de Direitos", "ABCD12", 4)
    path = xlsx(tmp_path, [MOVEMENT_HEADER, sold])
    assert "O lucro da venda paga imposto" in load_inputs([path]).unsupported[0]


def test_requested_transfer_of_rights_is_not_a_purchase(tmp_path: Path) -> None:
    rows = [
        row("Credito", "01/03/2026", "Direito de Subscrição", "ABCD12", 4),
        row("Credito", "12/03/2026", "Cessão de Direitos", "ABCD12", 4),
        row("Debito", "12/03/2026", "Cessão de Direitos - Solicitada", "ABCD12", 4),
        row("Debito", "13/03/2026", "Direitos de Subscrição - Não Exercido", "ABCD12", 0),
    ]
    inputs = load_inputs([xlsx(tmp_path, [MOVEMENT_HEADER, *rows])])
    assert not inputs.unsupported
    assert sum("não conta como compra nem como venda" in w for w in inputs.warnings) == 1


def test_only_equal_transfers_of_rights_cancel_out(tmp_path: Path) -> None:
    result = read(
        tmp_path,
        row("Credito", "12/03/2026", "Cessão de Direitos", "ABCD12", 4),
        row("Debito", "12/03/2026", "Cessão de Direitos - Solicitada", "ABCD12", 3),
    )
    assert len(result.right_transfers) == 1
    assert any("solicitada (ABCD12)" in w for w in result.warnings)


def test_auction_of_a_fraction_asks_for_the_sale(tmp_path: Path) -> None:
    rows = [
        row("Debito", "02/03/2026", "Fração em Ativos", "ABCD4", 0.5),
        row("Credito", "20/03/2026", "Leilão de Fração", "ABCD4", 0.5, 30, 15),
    ]
    sheet = xlsx(tmp_path, [MOVEMENT_HEADER, *rows])
    (message,) = load_inputs([sheet]).unsupported
    assert "venda de fração de ABCD4 em leilão, por R$ 15,00" in message
    assert "quantidade 0,5" in message

    typed = tmp_path / "a.csv"
    typed.write_text(
        "data;tipo;ticker;quantidade;preco\n2026-01-05;compra;ABCD4;10,5;10,00\n"
        "2026-03-20;venda;ABCD4;0,5;30,00\n",
        encoding="utf-8",
    )
    assert not load_inputs([sheet, typed]).unsupported


def test_fraction_waiting_for_its_auction_is_a_note(tmp_path: Path) -> None:
    result = read(tmp_path, row("Debito", "02/03/2026", "Fração em Ativos", "ABCD4", 0.5))
    assert not result.unsupported
    assert "fração de ABCD4" in result.warnings[0]


def test_custody_updates_are_one_note(tmp_path: Path) -> None:
    result = read(
        tmp_path,
        row("Credito", "02/03/2026", "Atualização", "ABCD4", 10),
        row("Credito", "02/04/2026", "Atualização", "ABCD4", 10),
        row("Credito", "02/04/2026", "Atualização", "EFGH3", 10),
    )
    (note,) = result.warnings
    assert "ABCD4, EFGH3" in note


@pytest.mark.filterwarnings("error::UserWarning")
def test_spreadsheet_without_a_default_style_is_read_in_silence(tmp_path: Path) -> None:
    original = xlsx(tmp_path, [MOVEMENT_HEADER, row("Credito", "02/03/2026", "X", "ABCD4", 1)])
    bare = tmp_path / "bare.xlsx"
    with zipfile.ZipFile(original) as source, zipfile.ZipFile(bare, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/styles.xml":
                content = re.sub(rb"<cellStyles.*?</cellStyles>", b"", content, flags=re.S)
            target.writestr(name, content)
    assert parse_b3_statement(bare).unsupported


def test_lending_is_not_a_missing_trade(tmp_path: Path) -> None:
    result = read(
        tmp_path,
        row("Credito", "02/03/2026", "Empréstimo", "PETR4", 100),
        row("Debito", "03/03/2026", "Transferência - Liquidação", "PETR4", 100),
        row("Credito", "20/03/2026", "Empréstimo", "PETR4", 100, 0.05, 5),
        # Other cases stay: a price, another asset, another time.
        row("Debito", "03/03/2026", "Transferência - Liquidação", "PETR4", 100, 30, 3000),
        row("Debito", "03/03/2026", "Transferência - Liquidação", "VALE3", 100),
        row("Debito", "10/03/2026", "Transferência - Liquidação", "PETR4", 100),
    )
    assert not result.unsupported
    assert not result.income  # with a price, the value may be that of the shares
    assert [(s.ticker, s.date.day) for s in result.settlements] == [
        ("PETR4", 3),
        ("VALE3", 3),
        ("PETR4", 10),
    ]
    refused, note = result.warnings
    assert "valor de R$ 5,00 não foi somado como remuneração" in refused
    assert "aluguel de ações (PETR4)" in note


def test_lending_fee_and_refund_are_income(tmp_path: Path) -> None:
    result = read(
        tmp_path,
        row("Credito", "02/03/2026", "Empréstimo", "PETR4", 100),
        row("Credito", "20/03/2026", "Empréstimo", "PETR4", 100, "-", 7.75),
        row("Credito", "23/03/2026", "Reembolso", "PETR4", 100, "-", 40),
        row(
            "Credito", "24/03/2026", "Reembolso - Juros Sobre Capital Próprio", "PETR4", 1, "-", 17
        ),
        row("Credito", "25/03/2026", "Reembolso", "PETR4", 100),
        row("Debito", "26/03/2026", "Empréstimo", "VALE3", 100, "-", 9),
    )
    assert not result.unsupported
    assert [(i.kind, i.gross) for i in result.income] == [
        (IncomeKind.LENDING_FEE, Decimal("7.75")),
        (IncomeKind.LENDING_REFUND, Decimal("40")),
        (IncomeKind.LENDING_REFUND, Decimal("17")),
    ]
    assert any("'Reembolso' de PETR4 sem valor" in w for w in result.warnings)
    assert any("'Empréstimo' de VALE3 com valor de R$ 9,00" in w for w in result.warnings)


def test_shares_coming_back_with_a_price_are_not_a_purchase(tmp_path: Path) -> None:
    label = "Transferência - Liquidação"
    result = read(
        tmp_path,
        row("Credito", "20/03/2026", "Empréstimo", "PETR4", 100, "-", 7.75),
        row("Credito", "23/03/2026", label, "PETR4", 100, 30, 3000),  # the return
        row("Credito", "24/03/2026", label, "PETR4", 100, 30, 3000),  # one loan, one return
        row("Credito", "23/03/2026", label, "PETR4", 50, 30, 1500),  # another quantity
        row("Credito", "19/03/2026", label, "PETR4", 100, 30, 3000),  # before the loan
        row("Debito", "23/03/2026", label, "PETR4", 100, 30, 3000),  # a sale is never hidden
    )
    assert [(s.side, s.date.day) for s in result.settlements] == [
        (Side.BUY, 24),
        (Side.BUY, 23),
        (Side.BUY, 19),
        (Side.SELL, 23),
    ]


def test_lending_in_the_return(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rows = [
        row("Credito", "20/03/2026", "Empréstimo", "PETR4", 100, "-", 7.75),
        row("Credito", "23/03/2026", "Reembolso", "PETR4", 100, "-", 40),
        row("Credito", "24/03/2026", "Empréstimo", "AAPL34", 10, "-", 1.25),
    ]
    path = str(xlsx(tmp_path, [MOVEMENT_HEADER, *rows]))
    main(["--sem-aviso", "anual", path, "--ano", "2026"])
    out = capsys.readouterr().out
    assert "Remuneração do aluguel de ações: R$ 9,00" in out
    assert "Reembolso de proventos de ações alugadas: R$ 40,00" in out
    assert "UNVERIFIED: o reembolso" in out
    main(["--sem-aviso", "declaracao", path, "--ano", "2026"])
    guide = capsys.readouterr().out
    assert "Aluguel de ações de PETR4" in guide
    assert "Rendimentos de aplicações financeiras" in guide


def test_transfer_between_brokers(tmp_path: Path) -> None:
    both = [row(way, "02/03/2026", "Transferência", "PETR4", 100) for way in ("Debito", "Credito")]
    assert not read(tmp_path, *both).unsupported
    alone = row("Credito", "02/03/2026", "Transferência", "PETR4", 100)
    (refused,) = read(tmp_path, *both, alone).unsupported
    assert "só entrou" in refused
    other = row("Credito", "02/03/2026", "Transferência", "PETR4", 50)
    assert len(read(tmp_path, both[0], other).unsupported) == 2


@pytest.mark.parametrize(
    "product", ["CDB - CDB000X - BANCO X", "LCI - 00X - BANCO X", "Tesouro Selic 2029"]
)
def test_fixed_income_is_skipped(tmp_path: Path, product: str) -> None:
    result = read(
        tmp_path,
        row("Credito", "02/03/2026", "Compra / Venda", product, 1, 1000, 1000),
        row("Credito", "02/03/2026", "Rendimento", product, 1, 10, 10),
        row("Debito", "02/03/2026", "VENCIMENTO", product, 1),
    )
    assert (result.unsupported, result.settlements, result.income) == ([], [], [])
    assert "3 linha(s) de renda fixa" in result.warnings[0]
    assert "isentas ou têm o imposto retido na fonte" in result.warnings[0]


def test_unknown_label_is_still_refused(tmp_path: Path) -> None:
    assert read(tmp_path, row("Credito", "02/03/2026", "Coisa nova", "PETR4", 1)).unsupported


def typed(tmp_path: Path, *lines: str) -> Inputs:
    path = tmp_path / "a.csv"
    path.write_text(
        "data;tipo;ticker;quantidade;preco;custos\n" + "\n".join(lines), encoding="utf-8"
    )
    return load_inputs([tmp_path])


def test_subscription_changes_the_average_price(tmp_path: Path) -> None:
    inputs = typed(
        tmp_path,
        "2026-01-05;compra;HGLG11;10;160,00",
        "2026-03-10;subscrição;HGLG11;5;145,00",
        "2026-04-10;venda;HGLG11;3;170,00",
    )
    ledger = build_ledger(inputs.classified(), inputs.events)
    # 10 x 160 + 5 x 145 = 2325, or 155 each; 3 x (170 - 155) = 45.
    assert ledger.realized[0].result == 45
    assert ledger.open_positions()[0].total_cost == 1860


def test_typed_subscription_wins_over_the_statement(tmp_path: Path) -> None:
    rows = [row("Debito", "12/03/2026", EXERCISED, "HGLG12", 5, 145, 725)]
    xlsx(tmp_path, [MOVEMENT_HEADER, *rows])
    inputs = typed(
        tmp_path, "2026-01-05;compra;HGLG11;10;160,00", "2026-03-10;subscricao;HGLG11;5;145,00"
    )
    assert len(inputs.events) == 1
    assert not inputs.unsupported


def test_subscription_needs_a_price(tmp_path: Path) -> None:
    inputs = typed(tmp_path, "2026-03-10;subscricao;HGLG11;5;0")
    assert "preço da subscrição" in inputs.unsupported[0]
