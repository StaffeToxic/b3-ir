import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

import b3_ir.data
from b3_ir.domain.assessment import CarryState, assess_month
from b3_ir.domain.classify import classify
from b3_ir.domain.models import (
    AssetClass,
    Operation,
    OptionEvent,
    OptionEventKind,
    Side,
    TradeType,
)
from b3_ir.domain.option_codes import OptionType, is_option, option_type
from b3_ir.domain.options import (
    OpenOption,
    OptionOutcome,
    settle_options,
)
from b3_ir.domain.positions import PositionLedger, build_positions
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO
from tests.unit.factories import op

CALL = "PETRA30"
PUT = "PETRM30"
D1 = date(2026, 1, 5)
D2 = date(2026, 1, 12)
EXPIRY = date(2026, 1, 16)
LATER = date(2026, 2, 10)


def trade(
    day: date,
    side: Side,
    quantity: str,
    price: str,
    costs: str = "0",
    irrf: str = "0",
    ticker: str = CALL,
    trade_type: TradeType = TradeType.SWING,
) -> Operation:
    return replace(
        op(day, ticker, side, quantity, price, costs, irrf),
        asset_class=AssetClass.OPTION,
        trade_type=trade_type,
    )


def expiry(quantity: str, ticker: str = CALL) -> OptionEvent:
    return OptionEvent(
        EXPIRY, ticker, OptionEventKind.EXPIRY, Decimal(quantity), None, None, "sintetico"
    )


def exercise(quantity: str, ticker: str = CALL, strike: str = "30") -> OptionEvent:
    return OptionEvent(
        EXPIRY,
        ticker,
        OptionEventKind.EXERCISE,
        Decimal(quantity),
        Decimal(strike),
        "PETR4",
        "sintetico",
    )


def underlying_ledger(outcome: OptionOutcome, *stock_trades: Operation) -> PositionLedger:
    classified, _ = classify([*stock_trades, *outcome.exercises])
    return build_positions(classified)


# --- tickers -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ticker", "expected"),
    [
        ("PETRA30", OptionType.CALL),
        ("VALEL612", OptionType.CALL),
        ("PETRM30", OptionType.PUT),
        ("BOVAX125", OptionType.PUT),
        ("B3SAC14", OptionType.CALL),
        ("PETRA255W1", OptionType.CALL),
        ("PETRN255W5", OptionType.PUT),
        ("VALEF600E", OptionType.CALL),
        ("VALER600W2E", OptionType.PUT),
    ],
)
def test_option_tickers(ticker: str, expected: OptionType) -> None:
    assert is_option(ticker)
    assert option_type(ticker) is expected


@pytest.mark.parametrize(
    "ticker",
    ["PETR4", "PETR4F", "PETR4T", "PETR12", "B3SA3", "AAPL34", "HGLG11", "KLBN11", "BOVA11",
     "WINZ26", "PETRY30", "PETRA", "PETRA30W6", "petra30", "PETRA30\n", ""],
)  # fmt: skip
def test_other_tickers_are_not_options(ticker: str) -> None:
    assert not is_option(ticker)
    with pytest.raises(ValueError, match="opção"):
        option_type(ticker)


def test_no_listed_fund_looks_like_an_option() -> None:
    path = Path(b3_ir.data.__file__).parent / "ativos.csv"
    with path.open(encoding="utf-8") as handle:
        tickers = [row["ticker"] for row in csv.DictReader(handle, delimiter=";")]
    assert tickers
    assert [t for t in tickers if is_option(t)] == []


# --- premium trades ----------------------------------------------------------------------


def test_holder_closes_part_at_the_weighted_average() -> None:
    # Buys: 100 x 1.00 + 2 = 102; 300 x 2.00 + 6 = 606. Total 708 for 400 = 1.77 each.
    # Sells 100 x 3.00 with costs 3: 300 - 3 - 177 = 120. Left: 300 at 1.77.
    outcome = settle_options(
        [
            trade(D1, Side.BUY, "100", "1.00", "2"),
            trade(D1, Side.BUY, "300", "2.00", "6"),
            trade(D2, Side.SELL, "100", "3.00", "3", irrf="0.02"),
        ],
        [],
    )
    (realized,) = outcome.realized
    assert realized.result == Decimal("120")
    assert realized.sale_value == Decimal("300")
    assert realized.irrf == Decimal("0.02")
    assert realized.asset_class is AssetClass.OPTION
    assert realized.trade_type is TradeType.SWING
    assert outcome.open == [OpenOption(CALL, Decimal("300"), Decimal("531"))]


def test_writer_closes_part_at_the_weighted_average() -> None:
    # Sells: 100 x 2.00 - 1 = 199; 100 x 3.00 - 1 = 299. Net 498 for 200 = 2.49 each.
    # Buys back 50 x 1.00 with costs 1: received 125, costs 0.50; 125 - 0.50 - 50 - 1 = 73.50.
    outcome = settle_options(
        [
            trade(D1, Side.SELL, "100", "2.00", "1"),
            trade(D1, Side.SELL, "100", "3.00", "1"),
            trade(D2, Side.BUY, "50", "1.00", "1"),
        ],
        [],
    )
    (realized,) = outcome.realized
    assert realized.result == Decimal("73.50")
    assert realized.sale_value == Decimal("125")
    assert outcome.open == [OpenOption(CALL, Decimal("-150"), Decimal("373.50"))]


def test_sale_larger_than_the_position_flips_to_writer() -> None:
    # Holds 100 at 1.00. Sells 300 x 2.00 with costs 3: 100 close with costs 1:
    # 200 - 1 - 100 = 99. The other 200 open short: 400 - 2 = 398, or 1.99 each.
    outcome = settle_options(
        [trade(D1, Side.BUY, "100", "1.00"), trade(D2, Side.SELL, "300", "2.00", "3")], []
    )
    (realized,) = outcome.realized
    assert realized.result == Decimal("99")
    assert realized.sale_value == Decimal("200")
    assert outcome.open == [OpenOption(CALL, Decimal("-200"), Decimal("398"))]


def test_purchase_larger_than_the_position_flips_to_holder() -> None:
    # Short 100 at 2.00. Buys 200 x 0.50 with costs 2: 100 close: 200 - 50 - 1 = 149.
    # The other 100 open long: 50 + 1 = 51, or 0.51 each.
    outcome = settle_options(
        [trade(D1, Side.SELL, "100", "2.00"), trade(D2, Side.BUY, "200", "0.50", "2")], []
    )
    assert outcome.realized[0].result == Decimal("149")
    assert outcome.open == [OpenOption(CALL, Decimal("100"), Decimal("51"))]


def test_series_do_not_offset_each_other() -> None:
    outcome = settle_options(
        [trade(D1, Side.BUY, "100", "1"), trade(D2, Side.SELL, "100", "2", ticker="PETRA31")], []
    )
    assert outcome.realized == []
    assert [(o.ticker, o.quantity) for o in outcome.open] == [
        ("PETRA30", Decimal("100")),
        ("PETRA31", Decimal("-100")),
    ]


def test_day_trade_leaves_the_open_position_alone() -> None:
    # Day trade: 100 x 1.50 - 1 - (100 x 1.20 + 1) = 28. The 100 held at 1.00 stay.
    outcome = settle_options(
        [
            trade(D1, Side.BUY, "100", "1.00"),
            trade(D2, Side.BUY, "100", "1.20", "1", trade_type=TradeType.DAY),
            trade(D2, Side.SELL, "100", "1.50", "1", irrf="0.28", trade_type=TradeType.DAY),
        ],
        [],
    )
    (realized,) = outcome.realized
    assert realized.trade_type is TradeType.DAY
    assert realized.asset_class is AssetClass.OPTION
    assert realized.result == Decimal("28")
    assert realized.sale_value == Decimal("150")
    assert realized.irrf == Decimal("0.28")
    assert outcome.open == [OpenOption(CALL, Decimal("100"), Decimal("100"))]


def test_irrf_on_an_opening_sale_counts_in_the_month_it_was_withheld() -> None:
    # Sells 1000 x 25 in January (0,005% = 1.25) and buys back in February.
    outcome = settle_options(
        [
            trade(D1, Side.SELL, "1000", "25", irrf="1.25"),
            trade(LATER, Side.BUY, "1000", "20"),
        ],
        [],
    )
    opening, closing = outcome.realized
    assert (opening.date, opening.result, opening.sale_value) == (D1, ZERO, ZERO)
    assert opening.irrf == Decimal("1.25")
    assert (closing.result, closing.irrf) == (Decimal("5000"), ZERO)

    # February: 5000 x 15% = 750; minus the 1.25 carried from January = 748.75.
    _, carry = assess_month(2026, 1, [opening], CarryState())
    february, _ = assess_month(2026, 2, [closing], carry)
    assert february.tax_due == Decimal("748.75")


# --- expiry ------------------------------------------------------------------------------


def test_expiry_is_a_loss_for_the_holder() -> None:
    # Paid 100 x 1.50 + 2 = 152.
    outcome = settle_options([trade(D1, Side.BUY, "100", "1.50", "2")], [expiry("100")])
    (realized,) = outcome.realized
    assert realized.date == EXPIRY
    assert realized.result == Decimal("-152")
    assert realized.sale_value == ZERO
    assert outcome.open == []
    assert outcome.warnings == []


def test_expiry_is_a_gain_for_the_writer() -> None:
    # Received 100 x 1.50 - 2 = 148.
    outcome = settle_options([trade(D1, Side.SELL, "100", "1.50", "2")], [expiry("100")])
    (realized,) = outcome.realized
    assert realized.date == EXPIRY
    assert realized.result == Decimal("148")
    assert realized.sale_value == Decimal("150")
    assert outcome.open == []


# --- exercise ----------------------------------------------------------------------------


def test_call_holder_exercise_adds_the_premium_to_the_cost() -> None:
    # Art. 60, II, "a" and § 1º: cost = 100 x 30 + 100 x 2 + 5 = 3205.
    # Sold later at 35 with costs 4: 3500 - 4 - 3205 = 291.
    outcome = settle_options([trade(D1, Side.BUY, "100", "2", "5")], [exercise("100")])
    assert outcome.realized == []
    (bought,) = outcome.exercises
    assert (bought.ticker, bought.side, bought.exercise) == ("PETR4", Side.BUY, True)
    assert bought.gross_value + bought.costs == Decimal("3205")
    assert bought.irrf == ZERO

    ledger = underlying_ledger(outcome, op(LATER, "PETR4", Side.SELL, "100", "35", "4"))
    assert ledger.realized[0].result == Decimal("291")
    assert ledger.positions["PETR4"].quantity == ZERO


def test_call_holder_sale_on_the_exercise_date_is_not_day_trade() -> None:
    # Art. 60, II, "a": 100 x 35 - (100 x 30 + 200) = 300; art. 65, § 13, I: not day trade.
    outcome = settle_options([trade(D1, Side.BUY, "100", "2")], [exercise("100")])
    ledger = underlying_ledger(outcome, op(EXPIRY, "PETR4", Side.SELL, "100", "35"))
    (realized,) = ledger.realized
    assert realized.result == Decimal("300")
    assert realized.trade_type is TradeType.SWING


def test_call_writer_exercise_adds_the_premium_to_the_proceeds() -> None:
    # Art. 60, II, "b": shares cost 100 x 25 = 2500; premium 100 x 2 - 5 = 195.
    # 3000 + 195 - 2500 = 695, outside the R$ 20 mil exemption (art. 59, § 2º, IV).
    outcome = settle_options([trade(D2, Side.SELL, "100", "2", "5")], [exercise("100")])
    ledger = underlying_ledger(outcome, op(D1, "PETR4", Side.BUY, "100", "25"))
    (realized,) = ledger.realized
    assert realized.result == Decimal("695")
    assert realized.exercise
    # 695 x 15% = 104.25
    january, _ = assess_month(2026, 1, ledger.realized, CarryState())
    assert january.exempt == ZERO
    assert january.tax_due == Decimal("104.25")


def test_put_holder_exercise_deducts_the_premium() -> None:
    # Art. 60, II, "c": 100 x 30 - (100 x 25 + 100 x 1 + 3) = 397.
    outcome = settle_options(
        [trade(D1, Side.BUY, "100", "1", "3", ticker=PUT)], [exercise("100", PUT)]
    )
    ledger = underlying_ledger(outcome, op(EXPIRY, "PETR4", Side.BUY, "100", "25"))
    (realized,) = ledger.realized
    assert realized.result == Decimal("397")
    assert realized.exercise
    assert realized.trade_type is TradeType.SWING


def test_put_writer_exercise_deducts_the_premium_from_the_cost() -> None:
    # Art. 60, II, "d" and § 1º: cost = 100 x 30 - (100 x 1 - 3) = 2903.
    # Sold later at 32: 3200 - 2903 = 297.
    outcome = settle_options(
        [trade(D1, Side.SELL, "100", "1", "3", ticker=PUT)], [exercise("100", PUT)]
    )
    assert outcome.exercises[0].side is Side.BUY
    ledger = underlying_ledger(outcome, op(LATER, "PETR4", Side.SELL, "100", "32"))
    assert ledger.realized[0].result == Decimal("297")


def test_partial_exercise_and_expiry_of_the_rest_on_the_same_day() -> None:
    # 300 at 2.00 + costs 3 = 603, or 2.01 each. 100 exercised: cost 3000 + 201 = 3201.
    # 200 expire: -402. The events are given in reverse order on purpose.
    outcome = settle_options(
        [trade(D1, Side.BUY, "300", "2", "3")], [expiry("200"), exercise("100")]
    )
    assert outcome.realized[0].result == Decimal("-402")
    assert underlying_ledger(outcome).positions["PETR4"].total_cost == Decimal("3201")
    assert outcome.open == []


# --- refusals ----------------------------------------------------------------------------


@pytest.mark.parametrize("event", [expiry("100"), exercise("100")])
def test_event_without_position_is_refused(event: OptionEvent) -> None:
    with pytest.raises(UnsupportedOperationError, match="sem posição aberta"):
        settle_options([], [event])


@pytest.mark.parametrize("event", [expiry("101"), exercise("101")])
@pytest.mark.parametrize("side", list(Side))
def test_event_bigger_than_the_position_is_refused(event: OptionEvent, side: Side) -> None:
    with pytest.raises(UnsupportedOperationError, match="apenas 100"):
        settle_options([trade(D1, side, "100", "1")], [event])


def test_position_opened_after_the_event_does_not_cover_it() -> None:
    with pytest.raises(UnsupportedOperationError, match="sem posição aberta"):
        settle_options([trade(LATER, Side.BUY, "100", "1")], [expiry("100")])


def test_put_premium_above_the_strike_is_refused() -> None:
    # 1 - 2 would give the shares a negative cost.
    with pytest.raises(UnsupportedOperationError, match="prêmio recebido maior"):
        settle_options(
            [trade(D1, Side.SELL, "100", "2", ticker=PUT)], [exercise("100", PUT, strike="1")]
        )


def test_operations_must_be_classified_options() -> None:
    stock = replace(
        op(D1, "PETR4", Side.BUY, "1", "1"),
        asset_class=AssetClass.STOCK,
        trade_type=TradeType.SWING,
    )
    with pytest.raises(ValueError, match="não é de opção"):
        settle_options([stock], [])
    with pytest.raises(ValueError, match="não classificada"):
        settle_options([op(D1, CALL, Side.BUY, "1", "1")], [])


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"ticker": "PETR4"}, "código de opção"),
        ({"quantity": ZERO}, "positiva"),
        ({"strike": None}, "preço de exercício"),
        ({"strike": ZERO}, "positivo"),
        ({"underlying": None}, "ativo objeto"),
        ({"underlying": "PETRA31"}, "ativo objeto"),
    ],
)
def test_invalid_events(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        replace(exercise("100"), **changes)


def test_open_positions_are_reported() -> None:
    outcome = settle_options([trade(D1, Side.SELL, "100", "1")], [])
    (warning,) = outcome.warnings
    assert CALL in warning
    assert "lançador" in warning


# --- property ----------------------------------------------------------------------------

amounts = st.decimals(min_value="0.01", max_value="100", places=2).map(str)
option_trades = st.builds(
    trade,
    st.dates(D1, D2),
    st.sampled_from(Side),
    st.integers(min_value=1, max_value=10_000).map(str),
    amounts,
    amounts,
)


@given(st.lists(option_trades, min_size=1, max_size=10))
def test_realized_total_equals_net_premiums_once_everything_is_closed(
    trades: list[Operation],
) -> None:
    still_open = settle_options(trades, []).open
    events = [expiry(str(abs(position.quantity))) for position in still_open]
    outcome = settle_options(trades, events)
    assert outcome.open == []
    net = sum(
        ((o.gross_value if o.side is Side.SELL else -o.gross_value) - o.costs for o in trades),
        ZERO,
    )
    realized = sum((r.result for r in outcome.realized), ZERO)
    assert abs(realized - net) <= Decimal("1e-15")
