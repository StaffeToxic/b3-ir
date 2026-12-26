"""Crypto assets (specs/012-crypto-assets), with values computed by hand."""

import json
import random
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from b3_ir.cli import EXIT_ERROR, EXIT_INCOMPLETE, EXIT_OK, main
from b3_ir.crypto import load_crypto_year
from b3_ir.domain.crypto import CryptoYear
from b3_ir.domain.crypto_rules import CRYPTO_RULES, crypto_amount, crypto_rule
from b3_ir.errors import B3IRError, ParseError, UnsupportedOperationError

HEADER = "data;tipo;ativo;quantidade;valor;taxas;local;novo_ativo;nova_quantidade\n"
TODAY = date(2027, 2, 1)
D = Decimal


def write(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "cripto.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def assess(tmp_path: Path, *rows: str, year: int = 2026, today: date = TODAY) -> CryptoYear:
    return load_crypto_year(write(tmp_path, *rows), year, today)


def refusal(tmp_path: Path, *rows: str, year: int = 2026) -> str:
    with pytest.raises(B3IRError) as exc:
        assess(tmp_path, *rows, year=year)
    return str(exc.value)


def test_gain_above_the_limit(tmp_path: Path) -> None:
    # Cost: 100,000 + 200 of fees = 100,200 for 0.5 BTC; sold whole for 120,000 - 300 of fees.
    # Gain: 119,700 - 100,200 = 19,500. Tax: 19,500 x 15% = 2,925.
    result = assess(
        tmp_path,
        "10/01/2026;compra;BTC;0,5;100000;200;brasil;;",
        "15/06/2026;venda;BTC;0,5;120000;300;brasil;;",
    )
    (month,) = result.months
    assert (month.sales_total, month.taxable, month.tax) == (D(120000), D(19500), D(2925))
    assert month.darf is not None
    assert (month.darf.code, month.darf.amount) == ("1897", D(2925))
    assert month.darf.due_date == date(2026, 7, 31)  # Friday
    assert month.warnings == ()
    assert result.holdings == ()
    assert not result.unverified
    assert not result.incomplete


@pytest.mark.parametrize(
    ("second_sale", "exempt", "taxable"),
    [
        # Costs are 1,000 each. Sales of 20,000 + 15,000 = 35,000: exempt, 19,000 + 14,000.
        ("15000", D(33000), D(0)),
        # One cent more and the gains of both are taxed: 19,000 + 14,000.01.
        ("15000,01", D(0), D("33000.01")),
    ],
)
def test_limit_adds_every_crypto(
    tmp_path: Path, second_sale: str, exempt: Decimal, taxable: Decimal
) -> None:
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;1000;;brasil;;",
        "02/01/2026;compra;ETH;1;1000;;propria;;",
        "03/02/2026;venda;BTC;1;20000;;brasil;;",
        f"04/02/2026;venda;ETH;1;{second_sale};;propria;;",
    )
    (month,) = result.months
    assert (month.exempt, month.taxable) == (exempt, taxable)


def test_fee_does_not_lower_the_total_of_the_limit(tmp_path: Path) -> None:
    # 35,100 - 200 of fees = 34,900, but the price of the sale is over 35,000.
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;30000;;brasil;;",
        "03/02/2026;venda;BTC;1;35100;200;brasil;;",
    )
    assert result.months[0].taxable == D(4900)


def test_loss_is_not_offset_in_the_same_month(tmp_path: Path) -> None:
    # BTC: 50,000 - 40,000 = +10,000. ETH: 20,000 - 28,000 = -8,000.
    # Tax on 10,000, not on 2,000: 1,500.
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;40000;;brasil;;",
        "02/01/2026;compra;ETH;10;28000;;brasil;;",
        "03/02/2026;venda;ETH;10;20000;;brasil;;",
        "04/02/2026;venda;BTC;1;50000;;brasil;;",
    )
    (month,) = result.months
    assert (month.gains, month.losses, month.tax) == (D(10000), D(8000), D(1500))
    assert any("não pode ser descontado" in w for w in month.warnings)


def test_swap_is_a_sale_and_its_value_is_the_new_cost(tmp_path: Path) -> None:
    # BTC given at 60,000 - 100 of fees, cost 40,000: gain 19,900, tax 2,985.
    # The 20 ETH cost 60,000. Sold for 61,000 in the next month: gain 1,000, tax 150.
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;40000;;brasil;;",
        "03/02/2026;troca;BTC;1;60000;100;brasil;ETH;20",
        "03/03/2026;venda;ETH;20;61000;;brasil;;",
    )
    swap, sale = result.months
    assert swap.sales[0].swapped_for == "ETH"
    assert (swap.taxable, swap.tax) == (D(19900), D(2985))
    assert (sale.taxable, sale.tax) == (D(1000), D(150))


def test_average_cost_is_flagged_only_when_the_method_matters(tmp_path: Path) -> None:
    # 1 at 10,000 and 1 at 30,000: average 20,000. Half sold for 50,000: gain 30,000.
    rows = (
        "02/01/2026;compra;BTC;1;10000;;brasil;;",
        "03/01/2026;compra;BTC;1;30000;;brasil;;",
    )
    part = assess(tmp_path, *rows, "03/02/2026;venda;BTC;1;50000;;brasil;;")
    assert part.months[0].taxable == D(30000)
    assert part.unverified
    assert part.holdings[0].total_cost == D(20000)
    # Everything sold: 100,000 - 40,000 with any method.
    whole = assess(tmp_path, *rows, "03/02/2026;venda;BTC;2;100000;;brasil;;")
    assert whole.months[0].taxable == D(60000)
    assert not whole.unverified
    # The rest of a balance sold in parts still depends on the method.
    rest = assess(
        tmp_path,
        *rows,
        "03/02/2026;venda;BTC;1;50000;;brasil;;",
        "03/03/2026;venda;BTC;1;50000;;brasil;;",
    )
    assert rest.months[1].sales[0].cost_unverified


def test_many_decimal_places(tmp_path: Path) -> None:
    # 0.00000003 of 0.00000004 for a cost of 40,000: 30,000. Gain 36,000 - 30,000.
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;0,00000004;40000;;brasil;;",
        "03/02/2026;venda;BTC;0,00000003;36000;;brasil;;",
    )
    assert result.months[0].taxable == D(6000)
    assert result.holdings[0].quantity == D("0.00000001")
    assert result.holdings[0].total_cost == D(10000)


@pytest.mark.parametrize(
    ("day", "code", "due", "unverified"),
    [
        ("10/03/2026", "4600", date(2026, 4, 30), False),
        ("10/04/2026", "4600", date(2026, 5, 29), True),
        ("10/05/2026", "1897", date(2026, 6, 30), False),
        # Banks are closed to the public on 31/12: Agenda Tributária, 30/12/2026.
        ("10/11/2026", "1897", date(2026, 12, 30), False),
    ],
)
def test_darf_code_and_due_date(
    tmp_path: Path, day: str, code: str, due: date, unverified: bool
) -> None:
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;40000;;brasil;;",
        f"{day};venda;BTC;1;50000;;brasil;;",
    )
    darf = result.months[0].darf
    assert darf is not None
    assert (darf.code, darf.due_date) == (code, due)
    assert result.unverified is unverified


def small_gain(day: str) -> tuple[str, str]:
    # Gain of 40: tax of 6.00, under the minimum of 10.00.
    return (f"{day};compra;BTC;1;40000;;brasil;;", f"{day};venda;BTC;1;40040;;brasil;;")


def test_tax_below_the_minimum_joins_the_next(tmp_path: Path) -> None:
    result = assess(tmp_path, *small_gain("10/06/2026"), *small_gain("10/08/2026"))
    june, august = result.months
    assert (june.darf, june.carryover) == (None, D(6))
    assert august.darf is not None
    assert august.darf.amount == D(12)  # 6 + 6


def test_tax_below_the_minimum_crosses_the_year(tmp_path: Path) -> None:
    result = assess(tmp_path, *small_gain("10/12/2025"), *small_gain("10/01/2026"))
    assert result.months[0].darf is not None
    assert result.months[0].darf.amount == D(12)


def test_tax_below_the_minimum_does_not_change_code(tmp_path: Path) -> None:
    # Lei 9.430/1996, art. 68, § 1º: "same code". March is 4600 and May is 1897.
    march, may = assess(tmp_path, *small_gain("10/03/2026"), *small_gain("10/05/2026")).months
    assert march.carryover == D(6)
    assert (may.darf, may.carryover) == (None, D(6))
    assert any("4600" in w for w in may.warnings)


def test_abroad_is_set_apart(tmp_path: Path) -> None:
    result = assess(
        tmp_path,
        "02/01/2026;compra;SOL;10;5000;;exterior;;",
        "02/01/2026;compra;SOL;1;600;;brasil;;",
        "03/02/2026;venda;SOL;5;9000;;exterior;;",
    )
    assert result.months == ()
    assert result.incomplete
    assert len(result.set_apart) == 2
    assert "14.754" in result.set_apart[0]
    assert result.holdings[0].total_cost == D(600)
    assert any("some a do exterior" in w for w in result.warnings)


def test_sales_abroad_put_the_exemption_in_doubt(tmp_path: Path) -> None:
    # 30,000 in Brazil is under the limit; with 6,000 abroad it is 36,000. Gain of 10,000.
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;20000;;brasil;;",
        "02/01/2026;compra;ETH;1;5000;;exterior;;",
        "03/02/2026;venda;BTC;1;30000;;brasil;;",
        "04/02/2026;venda;ETH;1;6000;;exterior;;",
    )
    (month,) = result.months
    assert (month.sales_total, month.sales_abroad, month.tax) == (D(30000), D(6000), D(1500))
    assert result.unverified


def test_opening_balance(tmp_path: Path) -> None:
    result = assess(
        tmp_path,
        "31/12/2025;saldo_inicial;BTC;2;50000;;brasil;;",
        "03/02/2026;venda;BTC;2;70000;;brasil;;",
    )
    assert result.months[0].taxable == D(20000)


def test_holdings_for_the_return(tmp_path: Path) -> None:
    result = assess(
        tmp_path,
        "02/01/2026;compra;BTC;1;5000;;brasil;;",
        "02/01/2026;compra;USDT;900;4999,99;;brasil;;",
        "02/01/2026;compra;XYZ;1;9000;;brasil;;",
        "02/01/2027;compra;BTC;1;9000;;brasil;;",
    )
    seen = [(h.asset, h.total_cost, h.code, h.in_return) for h in result.holdings]
    assert seen == [
        ("BTC", D(5000), "01", True),
        ("USDT", D("4999.99"), "03", False),
        ("XYZ", D(9000), None, True),
    ]
    assert result.finished
    assert not assess(
        tmp_path, "02/01/2026;compra;BTC;1;5000;;brasil;;", today=date(2026, 12, 31)
    ).finished


@pytest.mark.parametrize(
    ("day", "value", "name"),
    [
        ("10/06/2026", "30000", None),
        ("10/06/2026", "30000,01", "1.888"),
        ("10/07/2026", "35000", None),
        ("10/07/2026", "35000,01", "DeCripto"),
    ],
)
def test_monthly_report_note(tmp_path: Path, day: str, value: str, name: str | None) -> None:
    warnings = assess(tmp_path, f"{day};compra;BTC;1;{value};;propria;;").warnings
    assert [name in w for w in warnings] == ([] if name is None else [True])


def test_later_year_has_a_warning(tmp_path: Path) -> None:
    result = assess(tmp_path, "02/01/2027;compra;BTC;1;5000;;brasil;;", year=2027)
    assert any("confira se algo mudou para 2027" in w for w in result.warnings)


def test_first_band(tmp_path: Path) -> None:
    # Gains of 2,000,000 in 2025 and 3,000,000 in 2026 are exactly 5,000,000: 15%.
    rows = (
        "02/01/2025;compra;BTC;2;2000000;;brasil;;",
        "03/02/2025;venda;BTC;1;3000000;;brasil;;",
    )
    result = assess(tmp_path, *rows, "03/02/2026;venda;BTC;1;4000000;;brasil;;")
    assert result.months[0].tax == D(450000)
    assert "22,5%" in refusal(tmp_path, *rows, "03/02/2026;venda;BTC;1;4000000,01;;brasil;;")


BUY = "02/01/2026;compra;BTC;1;5000;;brasil;;"


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ((BUY, "03/01/2026;venda;BTC;1,1;9000;;brasil;;"), "saíram 1,1; falta uma compra"),
        ((BUY, "01/01/2026;compra;BTC;1;5000;;brasil;;"), "ordene o arquivo"),
        ((BUY, "03/01/2026;saldo_inicial;BTC;1;9000;;brasil;;"), "só um dos dois"),
        (("02/01/2026;saldo_inicial;BTC;1;9000;;brasil;;", BUY), "fim do dia"),
        (("02/01/2026;staking;BTC;1;5000;;brasil;;",), "Staking"),
        (("02/01/2026;compra;BTC;1;5000;;;;",), "local inválido"),
        (("02/01/2026;compra;BTC;1;0;;brasil;;",), "maior que zero"),
        (("02/01/2026;compra;BTC;0;10;;brasil;;",), "quantidade"),
        (("02/01/2026;compra;;1;10;;brasil;;",), "falta o nome"),
        (("02/01/2026;compra;BTC;1;10;-1;brasil;;",), "negativas"),
        (("02/01/2026;compra;BTC;1.000;10;;brasil;;",), "ambíguo"),
        (("02/01/2026;compra;BTC;1;10;;brasil;ETH;1",), "não usa novo_ativo"),
        (("02/01/2026;venda;BTC;1;10;11;brasil;;",), "maiores que o valor"),
        (("02/01/2026;troca;BTC;1;10;;brasil;;",), "troca precisa"),
        (("02/01/2026;troca;BTC;1;10;;brasil;BTC;1",), "por ele mesmo"),
        (("02/01/2026;troca;BTC;1;10;;brasil;BRL;10",), "é moeda"),
        (("31/12/2025;saldo_inicial;BTC;1;10;1;brasil;;",), "não usa a coluna taxas"),
        (("02/01/2026;compra;BTC;1;10;;brasil;;;9",), "mais valores"),
        ((), "nenhuma operação"),
    ],
)
def test_refusals(tmp_path: Path, rows: tuple[str, ...], message: str) -> None:
    assert message in refusal(tmp_path, *rows)


@pytest.mark.parametrize(("year", "message"), [(2023, "começa em 2024"), (2028, "não começou")])
def test_years_refused(tmp_path: Path, year: int, message: str) -> None:
    assert message in refusal(tmp_path, BUY, year=year)


@pytest.mark.parametrize(
    ("header", "message"),
    [
        ("data;tipo;ativo;quantidade;valor", "ausentes: local"),
        ("data;tipo;ativo;quantidade;valor;local;custos", "desconhecidas: custos"),
        ("data;tipo;ativo;quantidade;valor;local;local", "repetidas: local"),
        ('data;tipo;ativo;quantidade;valor;local\n"aberta', "aspas"),
    ],
)
def test_bad_header(tmp_path: Path, header: str, message: str) -> None:
    path = tmp_path / "x.csv"
    path.write_text(header, encoding="utf-8")
    with pytest.raises(ParseError, match=message):
        load_crypto_year(path, 2026, TODAY)


@pytest.mark.parametrize("seed", range(60))
def test_random_files_against_a_separate_calculation(tmp_path: Path, seed: int) -> None:
    """Fractions, one pass and no classes: shares no code with the program."""
    rng = random.Random(seed)
    held = {name: [Fraction(0), Fraction(0)] for name in ("BTC", "ETH", "USDT")}
    sold: dict[int, Fraction] = {}
    gains: dict[int, Fraction] = {}
    rows = []
    for month in range(1, 13):
        for _ in range(rng.randint(0, 5)):
            name = rng.choice(list(held))
            value, fee = Fraction(rng.randint(100, 3_000_000), 100), Fraction(rng.randint(0, 99), 9)
            fee = Fraction(int(fee * 100), 100)
            quantity, cost = held[name]
            text = (
                f"05/{month:02d}/2026;{{}};{name};{{}};{float(value):.2f};{float(fee):.2f};brasil"
            )
            if quantity == 0 or rng.random() < 0.4:
                bought = Fraction(rng.randint(1, 10**9), 10**8)
                rows.append(text.format("compra", f"{float(bought):.8f}") + ";;")
                held[name] = [quantity + bought, cost + value + fee]
                continue
            units = int(quantity * 10**8)
            out = Fraction(rng.choice([units, rng.randint(1, units)]), 10**8)
            part = cost * out / quantity
            sold[month] = sold.get(month, Fraction(0)) + value
            gains[month] = gains.get(month, Fraction(0)) + max(value - fee - part, Fraction(0))
            held[name] = [quantity - out, cost - part]
            if rng.random() < 0.5:
                rows.append(text.format("venda", f"{float(out):.8f}") + ";;")
            else:
                other = rng.choice([n for n in held if n != name])
                new = Fraction(rng.randint(1, 10**9), 10**8)
                rows.append(
                    text.format("troca", f"{float(out):.8f}") + f";{other};{float(new):.8f}"
                )
                held[other] = [held[other][0] + new, held[other][1] + value]
    if not rows:
        return
    result = assess(tmp_path, *rows)

    def close(a: Decimal, b: Fraction) -> bool:
        return abs(Fraction(a) - b) < Fraction(1, 10**12)

    assert [int(m.month[-2:]) for m in result.months] == sorted(sold)
    waiting = {"4600": Fraction(0), "1897": Fraction(0)}
    for got in result.months:
        month = int(got.month[-2:])
        taxable = gains[month] if sold[month] > 35000 else Fraction(0)
        assert close(got.sales_total, sold[month])
        assert close(got.gains, gains[month])
        assert close(got.taxable, taxable)
        code = "4600" if month <= 4 else "1897"
        due = waiting[code] + taxable * 15 / 100
        cents = Fraction(int(due * 100 + Fraction(1, 2)), 100)  # half up
        waiting[code] = cents if cents < 10 else Fraction(0)
        if cents >= 10:
            assert got.darf is not None
            assert (got.darf.code, Fraction(got.darf.amount)) == (code, cents)
        else:
            assert got.darf is None
    assert {h.asset for h in result.holdings} == {n for n, (q, _) in held.items() if q > 0}
    for holding in result.holdings:
        assert Fraction(holding.quantity) == held[holding.asset][0]
        assert close(holding.total_cost, held[holding.asset][1])


def test_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write(
        tmp_path,
        "02/01/2025;compra;BTC;1;40000;;brasil;;",
        "02/01/2025;compra;PEPE;1;6000;;brasil;;",
        "03/02/2025;venda;BTC;1;50000;;brasil;;",
    )
    assert main(["--sem-aviso", "cripto", str(path), "--ano", "2025"]) == EXIT_OK
    out = capsys.readouterr().out
    # 10,000 x 15%; February 2025 is due on Monday, 31 March.
    assert "DARF 4600: R$ 1.500,00 (período 2025-02, vence 31/03/2025)" in out
    assert "PEPE: 1, custo R$ 6.000,00 (código 02, 10 ou 99: confira)" in out

    assert main(["--sem-aviso", "cripto", str(path), "--ano", "2025", "--formato", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["months"][0]["darf"]["amount"] == "1500.00"
    assert (data["incomplete"], data["unverified"]) == (False, False)


def test_command_without_sales_and_abroad(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write(tmp_path, "02/01/2025;compra;BTC;1;40000;;exterior;;")
    assert main(["--sem-aviso", "cripto", str(path), "--ano", "2025"]) == EXIT_INCOMPLETE
    captured = capsys.readouterr()
    assert "Nenhuma venda de criptoativo no Brasil em 2025." in captured.out
    assert "não suportado" in captured.err
    assert main(["--sem-aviso", "cripto", str(tmp_path / "nada.csv"), "--ano", "2025"]) == (
        EXIT_ERROR
    )


def test_rules_have_sources_and_do_not_overlap() -> None:
    for rule in CRYPTO_RULES:
        assert rule.source
        assert rule.description
    for rule_id in {rule.id for rule in CRYPTO_RULES}:
        for year in (2024, 2025, 2026, 2027):
            for month in range(1, 13):
                day = date(year, month, 1)
                versions = [r for r in CRYPTO_RULES if r.id == rule_id and r.applies_on(day)]
                assert len(versions) == 1, (rule_id, day)
    with pytest.raises(KeyError):
        crypto_rule("nada", date(2026, 1, 1))
    with pytest.raises(UnsupportedOperationError):
        crypto_rule("crypto_gain_rate", date(2023, 12, 31))
    with pytest.raises(TypeError):
        crypto_amount("crypto_darf_code", date(2026, 1, 1))
