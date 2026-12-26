"""What several files repeat, and what used to change the tax without notice."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir.cli import EXIT_INCOMPLETE, main
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import IncomeKind, MonthlyAssessment, Position
from b3_ir.inputs import Inputs, load_inputs
from b3_ir.money import parse_number
from tests.unit.test_b3_statements import MOVEMENT_HEADER, TRADE_HEADER, xlsx

HEADER = "data;tipo;ticker;quantidade;preco;custos;irrf;corretora;novo_ticker"
ROUND_TRIP = ("2026-03-02;compra;BOVA11;100;100,00;;;;", "2026-04-02;venda;BOVA11;100;120,00;;;;")


def csv_file(tmp_path: Path, *rows: str, name: str = "ops.csv") -> Path:
    path = tmp_path / name
    path.write_text("\n".join((HEADER, *rows)), encoding="utf-8")
    return path


def trade(day: str, side: str, ticker: str, quantity: int, price: float, broker: str = "XP"):  # type: ignore[no-untyped-def]
    return [day, side, "Mercado à Vista", "-", broker, ticker, quantity, price, quantity * price]


def movement(direction: str, day: str, label: str, product: str, quantity: int, value: object):  # type: ignore[no-untyped-def]
    return [direction, day, label, product, "XP", quantity, "-", value]


def months(inputs: Inputs, year: int = 2026) -> list[MonthlyAssessment]:
    ledger = build_ledger(inputs.classified(), inputs.events)
    inputs.warnings.extend(ledger.warnings)
    return assess_years(ledger.realized, year, inputs.prior_losses)[year]


def position(inputs: Inputs, ticker: str) -> Position:
    return build_ledger(inputs.classified(), inputs.events).positions[ticker]


def test_same_csv_twice_counts_once(tmp_path: Path) -> None:
    inputs = load_inputs(
        [csv_file(tmp_path, *ROUND_TRIP), csv_file(tmp_path, *ROUND_TRIP, name="copia.csv")]
    )
    (april,) = months(inputs)
    assert april.tax_due == Decimal("300")  # 100 * (120 - 100) * 15%
    assert any("2 linha(s) iguais" in w for w in inputs.warnings)


def test_repeats_inside_one_file_are_kept(tmp_path: Path) -> None:
    inputs = load_inputs([csv_file(tmp_path, ROUND_TRIP[0], ROUND_TRIP[0])])
    assert position(inputs, "BOVA11").quantity == 200


def test_overlapping_trade_statements(tmp_path: Path) -> None:
    buy = trade("02/03/2026", "Compra", "BOVA11", 100, 100)
    sell = trade("02/04/2026", "Venda", "BOVA11", 100, 120)
    # The two buys of the first file are real executions; the second file repeats them.
    first = xlsx(tmp_path, [TRADE_HEADER, buy, buy], "a.xlsx")
    second = xlsx(tmp_path, [TRADE_HEADER, buy, buy, sell], "b.xlsx")
    inputs = load_inputs([first, second])
    assert position(inputs, "BOVA11").quantity == 100
    assert any("períodos sobrepostos: 2 linha(s)" in w for w in inputs.warnings)


def test_overlapping_movement_statements(tmp_path: Path) -> None:
    rows = [
        MOVEMENT_HEADER,
        movement("Credito", "10/03/2026", "Dividendo", "PETR4 - PETROBRAS", 100, 1000),
        movement("Credito", "12/03/2026", "Desdobro", "PETR4 - PETROBRAS", 100, "-"),
    ]
    inputs = load_inputs(
        [
            csv_file(tmp_path, "2026-01-05;compra;PETR4;100;30,00;;;;"),
            xlsx(tmp_path, rows, "a.xlsx"),
            xlsx(tmp_path, rows, "b.xlsx"),
        ]
    )
    assert [i.gross for i in inputs.income] == [Decimal(1000)]
    held = position(inputs, "PETR4")
    assert (held.quantity, held.average_price) == (200, 15)


def test_executions_in_one_source_and_the_whole_order_in_the_other(tmp_path: Path) -> None:
    typed = csv_file(
        tmp_path,
        "2026-03-02;compra;BOVA11;60;100,00;5,00;;;",
        "2026-03-02;compra;BOVA11;40;100,00;5,00;;;",
    )
    whole = trade("02/03/2026", "Compra", "BOVA11", 100, 100)
    inputs = load_inputs([typed, xlsx(tmp_path, [TRADE_HEADER, whole])])
    held = position(inputs, "BOVA11")
    assert (held.quantity, held.total_cost) == (100, 10010)


def test_sources_that_disagree_are_both_kept_with_a_warning(tmp_path: Path) -> None:
    typed = csv_file(tmp_path, "2026-03-02;compra;BOVA11;60;100,00;;;;")
    other = trade("02/03/2026", "Compra", "BOVA11", 100, 100)
    inputs = load_inputs([typed, xlsx(tmp_path, [TRADE_HEADER, other])])
    assert position(inputs, "BOVA11").quantity == 160
    assert any("compra de BOVA11 em 02/03/2026" in w for w in inputs.warnings)


def test_event_with_the_ex_date_replaces_the_credit_of_the_statement(tmp_path: Path) -> None:
    buy = "2026-01-05;compra;PETR4;1000;100,00;;;;"
    sale = "2026-03-10;venda;PETR4;500;50,00;;;;"
    statement = xlsx(
        tmp_path,
        [MOVEMENT_HEADER, movement("Credito", "12/03/2026", "Desdobro", "PETR4 - P", 1000, "-")],
    )
    doubtful = load_inputs([csv_file(tmp_path, buy, sale), statement])
    assert any("data ex" in w for w in doubtful.warnings)

    split = "2026-03-09;desdobramento;PETR4;1000;;;;;"
    inputs = load_inputs([csv_file(tmp_path, buy, split, sale), statement])
    held = position(inputs, "PETR4")
    # 100,000 / 2,000 = 50, the sale price: no gain, no loss.
    assert (held.quantity, held.average_price) == (1500, 50)
    assert months(inputs)[0].loss_balances["comum"] == 0


def test_reversed_income_and_income_that_is_not_from_a_fund(tmp_path: Path) -> None:
    path = xlsx(
        tmp_path,
        [
            MOVEMENT_HEADER,
            movement("Credito", "10/03/2026", "Dividendo", "PETR4 - P", 100, 1000),
            movement("Debito", "11/03/2026", "Dividendo", "PETR4 - P", 100, 1000),
            movement("Debito", "11/03/2026", "Dividendo", "VALE3 - V", 100, 7),
            movement("Credito", "12/03/2026", "Rendimento", "PETR4 - P", 100, 100),
            movement("Credito", "12/03/2026", "Rendimento", "HGLG11 - H", 10, 11),
        ],
    )
    inputs = load_inputs([path])
    assert [(i.ticker, i.kind) for i in inputs.income] == [("HGLG11", IncomeKind.FII_INCOME)]
    assert any("estorno" in u and "VALE3" in u for u in inputs.unsupported)
    assert any("'Rendimento' de PETR4" in u for u in inputs.unsupported)


def test_settlement_without_its_trade(tmp_path: Path) -> None:
    label = "Transferência - Liquidação"
    statement = xlsx(
        tmp_path,
        [
            MOVEMENT_HEADER,
            movement("Credito", "04/03/2026", label, "BOVA11 - B", 100, 10000),
            movement("Credito", "04/03/2026", label, "PETR4 - P", 100, 3000),
        ],
    )
    inputs = load_inputs([csv_file(tmp_path, ROUND_TRIP[0]), statement])
    (warning,) = [w for w in inputs.warnings if "Movimentação mostra" in w]
    assert "(PETR4)" in warning
    assert inputs.unsupported == []  # a missing purchase alone has no tax to pay


def test_missing_sales_make_the_result_incomplete(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    label = "Transferência - Liquidação"
    statement = xlsx(
        tmp_path,
        [
            MOVEMENT_HEADER,
            movement("Debito", "04/03/2026", label, "PETR4 - P", 100, 3000),
            movement("Debito", "06/04/2026", label, "PETR4 - P", 100, 3000),
            movement("Debito", "07/04/2026", label, "PETR4 - P", 100, 3000),
        ],
    )
    inputs = load_inputs([statement])
    (missing,) = inputs.unsupported
    assert "PETR4 em 03/2026, 04/2026. Elas podem ter imposto" in missing
    for command in (
        ["mensal", str(statement)],
        ["anual", str(statement), "--ano", "2026"],
        ["explicar", "2026-03", str(statement)],
    ):
        assert main(["--sem-aviso", *command]) == EXIT_INCOMPLETE
        output = capsys.readouterr().out
        assert "Resultado incompleto: nenhuma venda foi calculada" in output
        assert "Nenhuma venda no período" not in output
        assert "nenhum imposto novo" not in output


def test_no_sales_and_nothing_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = csv_file(tmp_path, "2026-03-02;compra;PETR4;100;30,00;;;;")
    assert main(["--sem-aviso", "mensal", str(path)]) == 0
    assert "Nenhuma venda no período." in capsys.readouterr().out


def test_ambiguous_number_is_refused_not_read_as_one(tmp_path: Path) -> None:
    inputs = load_inputs([csv_file(tmp_path, "2026-03-02;compra;PETR4;1.000;30,00;;;;")])
    assert inputs.operations == []
    assert any("número ambíguo: '1.000'; escreva 1000" in u for u in inputs.unsupported)


@pytest.mark.parametrize("text", ["1.000", "12.345.678", "1,000.00", "1.00,5", "1.0000,5", ""])
def test_numbers_refused(text: str) -> None:
    with pytest.raises(ValueError):
        parse_number(text)


@pytest.mark.parametrize(
    ("text", "value"),
    [("1.234,56", "1234.56"), ("R$ 1.000,00", "1000"), ("0.125", "0.125"), ("30.5", "30.5"),
     ("1000", "1000"), ("-0,01", "-0.01"), ("1000.125", "1000.125")],
)  # fmt: skip
def test_numbers_accepted(text: str, value: str) -> None:
    assert parse_number(text) == Decimal(value)


def test_day_trade_despite_the_spelling_of_the_broker(tmp_path: Path) -> None:
    buy = "2026-03-02;compra;PETR4;100;30,00;;;XP Investimentos;"
    same = load_inputs(
        [csv_file(tmp_path, buy, "2026-03-02;venda;PETR4;100;40,00;;;xp  investimentos;")]
    )
    assert months(same)[0].tax_due == Decimal("200")  # 1,000 * 20%, never exempt
    other = load_inputs([csv_file(tmp_path, buy, "2026-03-02;venda;PETR4;100;40,00;;;;")])
    months(other)
    assert any("corretoras diferentes (XP Investimentos, sem corretora)" in w
               for w in other.warnings)  # fmt: skip


def test_exemption_doubts(tmp_path: Path) -> None:
    unit = load_inputs(
        [csv_file(tmp_path, "2026-03-02;compra;TAEE11;100;30,00;;;;",
                  "2026-04-02;venda;TAEE11;100;40,00;;;;")]
    )  # fmt: skip
    (april,) = months(unit)
    assert april.exempt == 0
    assert april.tax_due == 150  # 1,000 * 15%
    assert any("units (TAEE11)" in w for w in april.warnings)

    # 15,000 of ordinary sales and 6,000 of day trade: 21,000 in the month.
    both = load_inputs(
        [csv_file(tmp_path, "2026-03-02;compra;PETR4;500;20,00;;;;",
                  "2026-04-02;venda;PETR4;500;30,00;;;;",
                  "2026-04-03;compra;VALE3;100;50,00;;;;",
                  "2026-04-03;venda;VALE3;100;60,00;;;;")]
    )  # fmt: skip
    (april,) = months(both)
    assert any("21000,00" in w for w in april.warnings)


@pytest.mark.parametrize(
    ("unit_price", "shares_sold", "exempt", "tax", "warned"),
    [
        # Shares: 10,000 sold with a gain of 5,000. Units: bought at 30.00, 300 sold.
        ("40,00", 500, 5000, 450, True),  # 3,000 of units taxed; 12,000 more in sales
        ("50,00", 500, 5000, 900, True),  # 25,000 in all, but only 10,000 of shares
        ("40,00", 1500, 0, 2700, False),  # 30,000 of shares: taxed under any reading
        ("30,00", 500, 5000, 0, False),  # units without a gain change nothing
    ],
)
def test_units_are_outside_the_exemption_and_its_limit(
    tmp_path: Path, unit_price: str, shares_sold: int, exempt: int, tax: int, warned: bool
) -> None:
    path = csv_file(
        tmp_path,
        "2026-03-02;compra;PETR4;1500;10,00;;;;",
        "2026-03-02;compra;TAEE11;300;30,00;;;;",
        f"2026-04-02;venda;PETR4;{shares_sold};20,00;;;;",
        f"2026-04-02;venda;TAEE11;300;{unit_price};;;;",
    )
    (april,) = months(load_inputs([path]))
    assert (april.exempt, april.tax_due) == (exempt, tax)
    assert any("units (TAEE11)" in w for w in april.warnings) is warned


def test_option_warnings(tmp_path: Path) -> None:
    reused = load_inputs(
        [csv_file(tmp_path, "2025-01-05;compra;PETRA300;1000;1,00;;;;",
                  "2026-01-06;venda;PETRA300;1000;0,50;;;;")]
    )  # fmt: skip
    months(reused)
    assert any("vencido em 01/2025" in w for w in reused.warnings)

    exercise = load_inputs(
        [csv_file(tmp_path, "2026-01-02;compra;PETR4;1000;20,00;;;;",
                  "2026-01-05;compra;PETRA300;1000;1,00;;;;",
                  "2026-01-16;exercicio;PETRA300;1000;30,00;;;;PETR4",
                  "2026-01-16;venda;PETR4;1000;35,00;;;;")]
    )  # fmt: skip
    months(exercise)
    assert any("exercício de opção e negócio à vista" in w for w in exercise.warnings)
    assert not any("ativo objeto" in w for w in exercise.warnings)


def test_dates_of_an_option_kept_open_within_its_month(tmp_path: Path) -> None:
    inputs = load_inputs(
        [csv_file(tmp_path, "2025-12-10;compra;PETRA300;1000;1,00;;;;",
                  "2026-01-06;venda;PETRA300;1000;0,50;;;;")]
    )  # fmt: skip
    months(inputs)
    assert not any("parece ter vencido" in w for w in inputs.warnings)
    assert date(2026, 1, 6) in {op.trade_date for op in inputs.operations}
