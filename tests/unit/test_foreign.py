"""Lei 14.754/2023, arts. 2º to 4º, 9º and 15. Expected values computed by hand.

The rates below are round numbers made up for the tests; test_ptax.py checks the real ones.
"""

from __future__ import annotations

import random
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from b3_ir.domain.foreign import ExchangeRate, ForeignKind, ForeignRow, ForeignYear, foreign_year
from b3_ir.errors import B3IRError, UnsupportedOperationError

D = Decimal
K = ForeignKind
TODAY = date(2030, 1, 1)


def rate(buying: str, selling: str) -> ExchangeRate:
    return ExchangeRate(D(buying), D(selling))


RATES = {
    ("USD", date(2024, 2, 1)): rate("4.99", "5.00"),
    ("USD", date(2024, 3, 1)): rate("5.49", "5.50"),
    ("USD", date(2024, 6, 3)): rate("5.90", "6.00"),
    ("USD", date(2024, 6, 4)): rate("6.10", "6.20"),
    ("USD", date(2024, 12, 30)): rate("6.05", "6.10"),
    ("USD", date(2025, 1, 2)): rate("6.15", "6.25"),
    ("USD", date(2025, 6, 2)): rate("5.60", "5.70"),
    ("USD", date(2026, 6, 1)): rate("5.00", "5.10"),
}


def row(kind: ForeignKind, day: date, asset: str = "AAA", **values: object) -> ForeignRow:
    values.setdefault("currency", "" if kind in (K.OPENING, K.PRIOR_LOSS) else "USD")
    numbers = {"quantity", "amount", "costs", "tax", "selling_rate", "buying_rate"}
    exact = {k: D(str(v)) if k in numbers and v is not None else v for k, v in values.items()}
    return ForeignRow(day, kind, asset, f"{kind}-{day}", **exact)  # type: ignore[arg-type]


def year(rows: list[ForeignRow], number: int = 2024, today: date = TODAY) -> ForeignYear:
    return foreign_year(rows, RATES, number, today)


def buy(day: date, quantity: str, amount: str, asset: str = "AAA", **more: object) -> ForeignRow:
    return row(K.BUY, day, asset, quantity=quantity, amount=amount, **more)


def sell(day: date, quantity: str, amount: str, asset: str = "AAA", **more: object) -> ForeignRow:
    return row(K.SELL, day, asset, quantity=quantity, amount=amount, **more)


FEB, MAR, JUN = date(2024, 2, 1), date(2024, 3, 1), date(2024, 6, 3)


def test_average_cost_in_reais_and_exchange_gain() -> None:
    # 10 x US$ 100 at 5.00 = R$ 5,000; 10 x US$ 120 at 5.50 = R$ 6,600; average R$ 580.
    # Sale: 5 x US$ 110 = US$ 550 at 6.00 = R$ 3,300; cost 5 x 580 = 2,900; gain R$ 400.
    # Tax: 400 x 15% = 60. Left: 15 x 580 = R$ 8,700.
    result = year([buy(FEB, "10", "1000"), buy(MAR, "10", "1200"), sell(JUN, "5", "550")])
    assert (result.result, result.tax, result.tax_due) == (D("400.00"), D("60.00"), D("60.00"))
    (asset,) = result.assets
    assert (asset.quantity, asset.cost, asset.gain) == (D(15), D("8700.00"), D("400.00"))


def test_exchange_gain_alone_is_taxed() -> None:
    # Bought and sold for US$ 1,000: (6.00 - 5.00) x 1,000 = R$ 1,000 of gain, tax R$ 150.
    result = year([buy(FEB, "10", "1000"), sell(JUN, "10", "1000")])
    assert (result.result, result.tax) == (D("1000.00"), D("150.00"))


def test_small_sales_are_not_exempt() -> None:
    # US$ 10 at 6.00 = 60, cost US$ 1 at 5.00 = 5: gain R$ 55, tax 8.25, far below R$ 35 mil.
    assert year([buy(FEB, "1", "1"), sell(JUN, "1", "10")]).tax == D("8.25")


def test_american_dividend_leaves_no_tax_here() -> None:
    # US$ 100 at 6.00 (selling) = R$ 600, tax here 90. Paid there: US$ 30 at 5.90 (buying) = 177.
    # The credit stops at 90; the other 87 are lost (art. 4º, §§ 1º and 4º).
    result = year([row(K.DIVIDEND, JUN, amount="100", tax="30", country="Estados Unidos")])
    assert (result.tax, result.foreign_tax, result.foreign_tax_credit) == (90, 177, 90)
    assert result.tax_due == 0
    assert any("R$ 87,00" in text for text in result.warnings)
    assert not any("UNVERIFIED" in text for text in result.warnings)


def test_credit_of_one_asset_does_not_pay_the_tax_of_another() -> None:
    # AAA: R$ 600, credit limited to 90. BBB: US$ 200 at 6.00 = 1,200, tax 180, none paid there.
    # Total 270 - 90 = 180, though 177 were paid abroad (IN RFB 2.180/2024, art. 12, § 2º).
    rows = [
        row(K.DIVIDEND, JUN, amount="100", tax="30", country="EUA"),
        row(K.INTEREST, JUN, "BBB", amount="200"),
    ]
    assert year(rows).tax_due == D("180.00")


def test_credit_below_the_limit_is_whole() -> None:
    # 10% abroad: US$ 10 x 5.90 = 59 against 90 here; 31 left to pay.
    result = year([row(K.DIVIDEND, JUN, amount="100", tax="10", country="reino unido")])
    assert (result.foreign_tax_credit, result.tax_due) == (D("59.00"), D("31.00"))


def test_credit_with_a_loss_uses_the_prudent_limit() -> None:
    # Dividend of AAA R$ 600, tax there 59. BBB: cost 1,000 x 5 = 5,000, sold 750 x 6 = 4,500: -500.
    # Year: 100, tax 15. Without the dividend: -500, tax 0. Limit 15 - 0 = 15.
    rows = [
        row(K.DIVIDEND, JUN, amount="100", tax="10", country="EUA"),
        buy(FEB, "1", "1000", "BBB"),
        sell(JUN, "1", "750", "BBB"),
    ]
    result = year(rows)
    assert (result.tax, result.foreign_tax_credit, result.tax_due) == (15, 15, 0)


def test_loss_in_the_same_asset_narrows_the_credit() -> None:
    # AAA: dividend 600 and loss of 500 -> 100. BBB: interest 1,200. Year 1,300, tax 195.
    # Narrow limit: 15% of 100 = 15. Wider reading: 15% of 600 = 90, so 59 would fit.
    rows = [
        buy(FEB, "1", "1000"),
        sell(JUN, "1", "750"),
        row(K.DIVIDEND, JUN, amount="100", tax="10", country="EUA"),
        row(K.INTEREST, JUN, "BBB", amount="200"),
    ]
    result = year(rows)
    assert (result.tax, result.foreign_tax_credit) == (D("195.00"), D("15.00"))
    assert any(text.startswith("UNVERIFIED") and "59,00" in text for text in result.warnings)


def test_gain_in_the_same_asset_does_not_widen_the_credit() -> None:
    # AAA: dividend 600, tax there 177, and gain of 1,000 -> 1,600, tax 240.
    # Narrow limit: 15% of 600 = 90. Wider reading: 15% of 1,600 = 240, so all 177 would fit.
    rows = [
        buy(FEB, "10", "1000"),
        sell(JUN, "10", "1000"),
        row(K.DIVIDEND, JUN, amount="100", tax="30", country="EUA"),
    ]
    result = year(rows)
    assert (result.tax, result.foreign_tax_credit) == (D("240.00"), D("90.00"))
    assert any(text.startswith("UNVERIFIED") and "177,00" in text for text in result.warnings)


def test_total_credit_never_passes_the_tax() -> None:
    # Two dividends of 600 with 90 or more paid there, and a loss of 600.
    # CCC: cost 1,080 x 5 = 5,400, sold 800 x 6 = 4,800: -600. Year 600, tax 90.
    # Alone, each dividend has a limit of 90 - 0 = 90; together they cannot pass 90.
    rows = [
        row(K.DIVIDEND, JUN, "AAA", amount="100", tax="30", country="EUA"),
        row(K.DIVIDEND, JUN, "BBB", amount="100", tax="30", country="EUA"),
        buy(FEB, "1", "1080", "CCC"),
        sell(JUN, "1", "800", "CCC"),
    ]
    result = year(rows)
    assert (result.tax, result.foreign_tax_credit, result.tax_due) == (90, 90, 0)


@pytest.mark.parametrize(
    ("country", "credit", "deducted"),
    [
        ("Alemanha", None, True),
        ("Estados Unidos da América", None, True),
        ("França", None, False),  # needs the investor's word
        ("França", True, True),
        ("EUA", False, False),  # can be refunded there: art. 4º, § 3º
    ],
)
def test_country_of_the_credit(country: str, credit: bool | None, deducted: bool) -> None:
    result = year([row(K.DIVIDEND, JUN, amount="100", tax="10", country=country, credit=credit)])
    assert result.foreign_tax_credit == (D("59.00") if deducted else 0)
    asked = any("não foi abatido" in text for text in result.warnings)
    assert asked == (credit is None and not deducted)


def test_losses_go_to_the_next_years_once() -> None:
    # 2024: 1,000 x 5 = 5,000, sold 750 x 6 = 4,500: loss 500, no tax.
    # 2025: interest 50 x 5.70 = 285: all covered, 215 left.
    # 2026: interest 100 x 5.10 = 510: 510 - 215 = 295, tax 44.25.
    rows = [
        buy(FEB, "1", "1000"),
        sell(JUN, "1", "750"),
        row(K.INTEREST, date(2025, 6, 2), amount="50"),
        row(K.INTEREST, date(2026, 6, 1), amount="100"),
    ]
    first, second, third = (year(rows, number) for number in (2024, 2025, 2026))
    assert (first.result, first.tax, first.loss_to_carry) == (-500, 0, 500)
    assert (second.prior_loss, second.loss_used, second.tax) == (500, 285, 0)
    assert second.loss_to_carry == 215
    assert (third.base, third.tax, third.loss_to_carry) == (295, D("44.25"), 0)


def test_stated_balances_replace_the_history() -> None:
    # Loss of 500 and 10 shares that cost R$ 5,000, both at 31/12/2024.
    # Sale of 4 x US$ 100 at 5.70 = 2,280; cost 2,000; gain 280, covered; 220 left; cost 3,000.
    end = date(2024, 12, 31)
    rows = [
        row(K.OPENING, end, quantity="10", amount="5000"),
        row(K.PRIOR_LOSS, end, "", amount="500"),
        sell(date(2025, 6, 2), "4", "400"),
    ]
    result = year(rows, 2025)
    assert (result.result, result.tax, result.loss_to_carry) == (280, 0, 220)
    assert (result.assets[0].previous_cost, result.assets[0].cost) == (5000, 3000)


def test_settlement_gives_the_rate_and_the_year() -> None:
    # Settled on 04/06 at 6.20, not on 03/06 at 6.00: 1,000 x (6.20 - 5.00) = 1,200.
    paid = sell(JUN, "10", "1000", received_on=date(2024, 6, 4))
    result = year([buy(FEB, "10", "1000"), paid])
    assert (result.result, result.warnings) == (D("1200.00"), ())
    # Sold on 30/12/2024, received on 02/01/2025 at 6.25: the gain of 1,250 is from 2025.
    late = sell(date(2024, 12, 30), "10", "1000", received_on=date(2025, 1, 2))
    rows = [buy(FEB, "10", "1000"), late]
    assert year(rows).result == 0
    assert any("fica para 2025" in text for text in year(rows).warnings)
    assert year(rows, 2025).result == D("1250.00")


def test_split_keeps_the_cost() -> None:
    # 10 shares for R$ 5,000 become 100; selling 10 takes R$ 500: 60 x 6.00 = 360, loss 140.
    rows = [buy(FEB, "10", "1000"), row(K.SPLIT, MAR, quantity="90"), sell(JUN, "10", "60")]
    result = year(rows)
    assert (result.result, result.assets[0].cost) == (D("-140.00"), D("4500.00"))
    back = year([*rows[:2], row(K.REVERSE_SPLIT, JUN, quantity="99")])
    assert (back.assets[0].quantity, back.assets[0].cost) == (1, 5000)


def test_purchase_of_the_day_enters_the_average_before_the_sale() -> None:
    # Average (5,000 + 7,200) / 20 = 610; sale of 10 x 120 x 6.00 = 7,200 - 6,100 = 1,100.
    rows = [buy(FEB, "10", "1000"), sell(JUN, "10", "1200"), buy(JUN, "10", "1200")]
    assert year(rows).result == D("1100.00")


def test_typed_rate_comes_first_and_is_told() -> None:
    result = year([row(K.INTEREST, JUN, amount="100", selling_rate="6.05")])
    assert result.result == D("605.00")
    assert any("no lugar da do Banco Central" in text for text in result.warnings)


def test_missing_rates_are_refused_together_with_the_last_one() -> None:
    rows = [
        row(K.INTEREST, date(2024, 6, 9), amount="1"),
        row(K.DIVIDEND, date(2026, 12, 31), "BBB", amount="1"),
        row(K.INTEREST, JUN, "CCC", amount="1", currency="JPY"),
    ]
    with pytest.raises(B3IRError) as error:
        year(rows, 2026)
    text = str(error.value)
    assert "09/06/2024" in text
    assert "6,20, de 04/06/2024" in text
    assert "a tabela vai até 01/06/2026" in text
    assert "não tem essa moeda" in text


def test_foreign_tax_needs_the_buying_rate() -> None:
    dividend = row(
        K.DIVIDEND, JUN, amount="100", currency="JPY", selling_rate="6", tax="1", country="EUA"
    )
    with pytest.raises(B3IRError, match="cotacao_compra"):
        year([dividend])


def test_costs_are_left_out_and_told() -> None:
    result = year([buy(FEB, "10", "1000", costs="5"), sell(JUN, "10", "1000", costs="5")])
    assert result.result == D("1000.00")
    assert any(text.startswith("UNVERIFIED: corretagem") for text in result.warnings)


def test_asset_kept_all_year_is_listed() -> None:
    result = year([buy(FEB, "10", "1000")], 2025)
    assert (result.assets[0].previous_cost, result.assets[0].cost) == (5000, 5000)
    assert result.tax_due == 0


def test_running_year_is_told() -> None:
    result = year([buy(FEB, "1", "1")], today=date(2024, 7, 1))
    assert any("ainda não acabou" in text for text in result.warnings)


END23, END24 = date(2023, 12, 31), date(2024, 12, 31)


@pytest.mark.parametrize(
    ("rows", "number", "message"),
    [
        ([buy(date(2023, 5, 2), "1", "1")], 2024, "saldo_inicial em 31/12/2023"),
        ([sell(JUN, "1", "1")], 2024, "só há 0"),
        ([buy(FEB, "1", "1"), sell(JUN, "2", "1")], 2024, "só há 1"),
        ([row(K.OPENING, JUN, quantity="1", amount="1")], 2025, "na data de 31/12"),
        ([row(K.OPENING, END24, quantity="1", amount="1")], 2024, "de 2025 em diante"),
        (
            [buy(FEB, "1", "1"), row(K.OPENING, END24, quantity="1", amount="1")],
            2025,
            "deixe só um",
        ),
        (
            [row(K.OPENING, END24, quantity="1", amount="1"), sell(END24, "1", "1")],
            2025,
            "retire a linha",
        ),
        ([row(K.PRIOR_LOSS, END23, "", amount="1")], 2024, "antes de 2024"),
        ([row(K.PRIOR_LOSS, END24, "", amount="1")], 2024, "deve ser de antes de 2024"),
        ([row(K.PRIOR_LOSS, END24, "", amount="1")] * 2, 2025, "só um prejuizo_anterior"),
        (
            [row(K.INTEREST, JUN, amount="1"), row(K.PRIOR_LOSS, END24, "", amount="1")],
            2025,
            "já inclui",
        ),
        ([row(K.SPLIT, JUN, quantity="1")], 2024, "maior que a posição"),
        (
            [buy(FEB, "1", "1"), row(K.REVERSE_SPLIT, JUN, quantity="1")],
            2024,
            "maior que a posição",
        ),
        ([buy(FEB, "1", "1"), buy(JUN, "1", "1", currency="EUR")], 2024, "USD e em EUR"),
    ],
)
def test_refusals(rows: list[ForeignRow], number: int, message: str) -> None:
    with pytest.raises(B3IRError, match=message):
        year(rows, number)


def test_years_before_the_law_are_refused() -> None:
    with pytest.raises(UnsupportedOperationError, match="a partir de 2024"):
        year([], 2023)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"kind": K.BUY, "amount": "1"}, "quantidade"),
        ({"kind": K.BUY, "quantity": "1"}, "valor"),
        ({"kind": K.INTEREST, "amount": "1", "currency": ""}, "moeda"),
        ({"kind": K.INTEREST, "amount": "1", "currency": "BRL"}, "moeda"),
        ({"kind": K.OPENING, "quantity": "1", "amount": "1", "currency": "USD"}, "reais"),
        ({"kind": K.DIVIDEND, "amount": "1", "tax": "1"}, "país"),
        ({"kind": K.DIVIDEND, "amount": "1", "credit": True}, "abater"),
        ({"kind": K.DIVIDEND, "amount": "1", "tax": "-1", "country": "EUA"}, "negativos"),
        ({"kind": K.INTEREST, "amount": "1", "selling_rate": "0"}, "cotação"),
        ({"kind": K.INTEREST, "amount": "1", "asset": ""}, "ativo"),
        ({"kind": K.PRIOR_LOSS, "amount": "1"}, "não usa a coluna ativo"),
        (
            {"kind": K.SELL, "quantity": "1", "amount": "1", "received_on": FEB},
            "antes da venda",
        ),
    ],
)
def test_invalid_rows(values: dict[str, object], message: str) -> None:
    kind = values.pop("kind")
    with pytest.raises(ValueError, match=message):
        row(kind, JUN, **values)  # type: ignore[arg-type]


# A second calculation, in fractions and without sharing code with b3_ir.


def _round(value: Fraction) -> Fraction:
    """Half up, away from zero, to cents."""
    cents = (abs(value) * 100 + Fraction(1, 2)).__floor__()
    return Fraction(cents if value >= 0 else -cents, 100)


def _oracle(events: list[tuple], rates: dict, target: int) -> tuple[Fraction, ...]:  # type: ignore[type-arg]
    loss = Fraction(0)
    held: dict[str, list[tuple[Fraction, Fraction]]] = defaultdict(list)
    results: dict[tuple[int, str], Fraction] = defaultdict(Fraction)
    paid: dict[tuple[int, str], Fraction] = defaultdict(Fraction)
    taxed: dict[tuple[int, str], Fraction] = defaultdict(Fraction)
    for day, kind, name, quantity, amount, tax in events:
        buying, selling = rates[day]
        key = (day.year, name)
        if kind == "compra":
            held[name].append((quantity, amount * selling))
        elif kind == "venda":
            total = sum(q for q, _ in held[name])
            cost = sum(c for _, c in held[name])
            part = cost * quantity / total
            results[key] += amount * selling - part
            held[name] = [(total - quantity, cost - part)] if total > quantity else []
        else:
            results[key] += amount * selling
            if tax:
                paid[key] += tax * buying
                taxed[key] += amount * selling
    for number in range(2024, target + 1):
        mine = {n: _round(v) for (y, n), v in results.items() if y == number}
        net = sum(mine.values(), Fraction(0)) - loss
        due = _round(max(net, Fraction(0)) * 15 / 100)
        credit = Fraction(0)
        for name, value in mine.items():
            income = max(min(value, taxed[(number, name)]), Fraction(0))
            without = max(net - income, Fraction(0))
            limit = _round((max(net, Fraction(0)) - without) * 15 / 100)
            credit += min(limit, _round(paid[(number, name)]))
        credit = min(credit, due)
        loss = max(-net, Fraction(0))
    costs = sum((_round(sum(c for _, c in lots)) for lots in held.values()), Fraction(0))
    return due, credit, loss, costs


@pytest.mark.parametrize("seed", range(200))
def test_against_a_second_calculation(seed: int) -> None:
    rng = random.Random(seed)
    day, held = date(2024, 1, 2), defaultdict(int)
    events, rows, rates, table = [], [], {}, {}
    for _ in range(rng.randint(5, 60)):
        day += timedelta(days=rng.randint(1, 25))
        if day.year > 2026:
            break
        buying = Fraction(rng.randint(45000, 65000), 10000)
        rates[day] = (buying, buying + Fraction(6, 10000))
        table[("USD", day)] = ExchangeRate(
            D(buying.numerator) / D(buying.denominator),
            D(rates[day][1].numerator) / D(rates[day][1].denominator),
        )
        name = rng.choice(["AAA", "BBB", "CCC"])
        kind = rng.choice([K.BUY, K.BUY, K.SELL, K.DIVIDEND])
        if kind is K.SELL and not held[name]:
            kind = K.BUY
        quantity = rng.randint(1, held[name] if kind is K.SELL else 50)
        cents = rng.randint(1, 500000)
        tax = cents * rng.choice([0, 10, 30]) // 100 if kind is K.DIVIDEND else 0
        if kind is not K.DIVIDEND:
            held[name] += quantity if kind is K.BUY else -quantity
        events.append(
            (day, kind.value, name, Fraction(quantity), Fraction(cents, 100), Fraction(tax, 100))
        )
        values: dict[str, object] = {"amount": D(cents) / 100}
        if kind is not K.DIVIDEND:
            values["quantity"] = quantity
        if tax:
            values |= {"tax": D(tax) / 100, "country": "EUA"}
        rows.append(row(kind, day, name, **values))
    rng.shuffle(rows)
    for target in (2024, 2025, 2026):
        seen = [event for event in events if event[0].year <= target]
        got = foreign_year(rows, table, target, TODAY)
        ours = (
            got.tax,
            got.foreign_tax_credit,
            got.loss_to_carry,
            sum(item.cost for item in got.assets),
        )
        assert tuple(map(Fraction, ours)) == _oracle(seen, rates, target)
