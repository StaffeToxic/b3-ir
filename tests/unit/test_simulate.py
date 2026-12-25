"""Hypothetical sales with hand-computed effects."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from b3_ir.domain.models import CorporateEvent, EventKind, Side
from b3_ir.domain.simulate import HypotheticalSale, simulate
from b3_ir.errors import B3IRError
from b3_ir.report.explain_text import simulation_report
from tests.unit.factories import op

BUY = op(date(2026, 1, 5), "PETR4", Side.BUY, "2000", "20")
DAY = date(2026, 3, 10)


def sale(quantity: str, price: str, ticker: str = "PETR4") -> HypotheticalSale:
    return HypotheticalSale(ticker, Decimal(quantity), Decimal(price))


def test_sale_within_the_limit() -> None:
    # 100 * 30 = 3,000 <= 20,000: gain 1,000 exempt; 17,000 still fit in the month.
    result = simulate([BUY], [], [sale("100", "30")], DAY)
    assert result.tax_difference == 0
    assert result.after.exemption.exempt == 1000
    assert (result.exemption.crossed, result.exemption.remaining) == (False, 17000)
    assert "Ainda cabem no limite deste mês: R$ 17.000,00" in simulation_report(result)


def test_sale_that_crosses_the_limit_taxes_the_whole_month() -> None:
    # Real sale: 500 * 30 = 15,000, gain 5,000, exempt. Simulated: 200 * 30 = 6,000 ->
    # 21,000 in the month. Gain 5,000 + 2,000 - costs 10 = 6,990; 15% = 1,048.50;
    # IRRF 0.30 -> 1,048.20.
    real = op(date(2026, 3, 2), "PETR4", Side.SELL, "500", "30")
    result = simulate([BUY, real], [], [sale("200", "30")], DAY, Decimal(10), Decimal("0.30"))
    assert result.before.payment.tax_due == 0
    assert result.tax_difference == Decimal("1048.20")
    assert result.exemption.crossed
    assert result.exemption.remaining == 0
    text = simulation_report(result)
    assert "passam do limite" in text
    assert "R$ 1.048,20" in text
    assert "não uma recomendação" in text


def test_already_above_the_limit_is_not_a_crossing() -> None:
    # Real: 1,000 * 30 = 30,000, gain 10,000 -> 1,500. Simulated: 100 at 10, loss 1,000 ->
    # 9,000 * 15% = 1,350, 150 less.
    real = op(date(2026, 3, 2), "PETR4", Side.SELL, "1000", "30")
    result = simulate([BUY, real], [], [sale("100", "10")], DAY)
    assert result.tax_difference == -150
    assert not result.exemption.crossed
    assert "já passavam do limite" in simulation_report(result)


def test_etf_sale_does_not_use_the_stock_limit() -> None:
    # 300 * (130 - 100) = 9,000 * 15% = 1,350; stock sales stay at zero.
    etf = op(date(2026, 1, 5), "BOVA11", Side.BUY, "300", "100")
    result = simulate([etf], [], [sale("300", "130", "BOVA11")], DAY)
    assert result.tax_difference == 1350
    assert result.exemption.remaining == 20000


def test_sale_on_the_day_of_a_purchase_is_day_trade_at_the_same_broker() -> None:
    # 100 bought at 25 and sold at 30 on the same day: 500 * 20% = 100.
    bought = replace(op(DAY, "PETR4", Side.BUY, "100", "25"), broker="XP")
    result = simulate([BUY, bought], [], [sale("100", "30")], DAY)
    assert result.day_trades == ("PETR4",)
    assert result.tax_difference == 100
    assert "day trade" in simulation_report(result)


def test_sales_of_one_ticker_add_up_against_the_position() -> None:
    assert simulate([BUY], [], [sale("1500", "1"), sale("500", "1")], DAY)
    with pytest.raises(B3IRError, match=r"venda simulada de 2001 PETR4.* é de 2000"):
        simulate([BUY], [], [sale("1500", "1"), sale("501", "1")], DAY)
    with pytest.raises(B3IRError, match="é de 0"):
        simulate([BUY], [], [sale("1", "1", "VALE3")], DAY)


def test_date_before_the_latest_operation_or_event_is_refused() -> None:
    with pytest.raises(B3IRError, match="anterior à última operação"):
        simulate([BUY], [], [sale("1", "1")], date(2026, 1, 4))
    split = CorporateEvent(
        date(2026, 4, 1), "PETR4", EventKind.SPLIT, Decimal(2000), None, "sintetico"
    )
    with pytest.raises(B3IRError, match="01/04/2026"):
        simulate([BUY], [split], [sale("1", "1")], DAY)


def test_invalid_inputs() -> None:
    with pytest.raises(B3IRError, match="ao menos uma venda"):
        simulate([BUY], [], [], DAY)
    with pytest.raises(B3IRError, match="negativos"):
        simulate([BUY], [], [sale("1", "1")], DAY, Decimal(-1))
    with pytest.raises(ValueError, match="positiva"):
        sale("0", "1")
    with pytest.raises(ValueError, match="positivo"):
        sale("1", "0")
