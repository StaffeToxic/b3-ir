"""The assessment against a second implementation, written from docs/regras-fiscais.md.

The oracle below shares no code with b3_ir: it is naive, uses exact fractions and covers
day trades, average cost, corporate events, the exemption, losses, IRRF and the DARF.
Options are left out; test_options.py has their hand-computed cases.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest

from b3_ir.domain.assessment import MonthlyAssessment, assess_years
from b3_ir.domain.classify import classify
from b3_ir.domain.explain import explain
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import (
    AssetClass,
    CapitalReturn,
    CorporateEvent,
    EventKind,
    LedgerEvent,
    Operation,
    Side,
    TickerChange,
)

CLASSES = {
    "PETR4": "acao",
    "VALE3": "acao",
    "ITUB4": "acao",
    "BOVA11": "etf",
    "AAPL34": "bdr",
    "HGLG11": "fii",
    "KNCA11": "fiagro",
}
BUCKETS = {"acao": "comum", "etf": "comum", "bdr": "comum", "fii": "fii", "fiagro": "fii"}
RATES = {
    "comum": Fraction(15, 100),
    "day_trade": Fraction(20, 100),
    "fii": Fraction(20, 100),
}
CASES_PER_SEED = 150
TOLERANCE = Fraction(1, 10**12)


@dataclass(frozen=True)
class Trade:
    day: date
    ticker: str
    buy: bool
    quantity: Fraction
    price: Fraction
    costs: Fraction
    irrf: Fraction
    broker: str


@dataclass(frozen=True)
class Event:
    kind: str
    day: date
    ticker: str
    quantity: Fraction  # shares added, removed or received
    price: Fraction  # cost per bonus share, or the whole amount returned
    new_ticker: str = ""


@dataclass(frozen=True)
class Sale:
    day: date
    bucket: str
    limited: bool  # counts for the R$ 20 mil limit
    value: Fraction
    result: Fraction
    irrf: Fraction


@dataclass(frozen=True)
class Month:
    exempt: Fraction
    tax: Fraction
    irrf: Fraction
    darf: Fraction | None
    carried: Fraction


def oracle_day_trades(trades: list[Trade]) -> tuple[list[Sale], list[Trade]]:
    """Day-trade results and what is left of each trade."""
    groups: dict[tuple[date, str, str], list[Trade]] = defaultdict(list)
    for trade in trades:
        groups[trade.day, trade.ticker, trade.broker].append(trade)
    sales, rest = [], []
    for (day, ticker, _), group in groups.items():
        bought = sum(t.quantity for t in group if t.buy)
        sold = sum(t.quantity for t in group if not t.buy)
        matched = Fraction(min(bought, sold))
        left = {True: matched, False: matched}
        result = value = irrf = Fraction(0)
        for trade in group:
            part = min(left[trade.buy], trade.quantity)
            left[trade.buy] -= part
            share = part / trade.quantity
            result += part * trade.price * (-1 if trade.buy else 1) - trade.costs * share
            value += 0 if trade.buy else part * trade.price
            irrf += trade.irrf * share
            if share < 1:
                keep = 1 - share
                rest.append(
                    replace(
                        trade,
                        quantity=trade.quantity - part,
                        costs=trade.costs * keep,
                        irrf=trade.irrf * keep,
                    )
                )
        if matched:
            bucket = BUCKETS[CLASSES[ticker]]
            bucket = "day_trade" if bucket == "comum" else bucket
            sales.append(Sale(day, bucket, False, value, result, irrf))
    return sales, rest


def oracle_positions(
    trades: list[Trade], events: list[Event]
) -> tuple[list[Sale], dict[str, tuple[Fraction, Fraction]]]:
    """Swing sales and the closing (quantity, cost) of each ticker."""
    order = {"split": 0, "group": 0, "bonus": 0, "return": 1, "change": 2}
    timeline: list[tuple[date, int, Trade | Event]] = [
        *((e.day, order[e.kind], e) for e in events),
        *((t.day, 3 if t.buy else 4, t) for t in trades),
    ]
    sales = []
    held: dict[str, tuple[Fraction, Fraction]] = defaultdict(lambda: (Fraction(0), Fraction(0)))
    for _, _, item in sorted(timeline, key=lambda entry: entry[:2]):
        quantity, cost = held[item.ticker]
        if isinstance(item, Event):
            if item.kind == "group":
                quantity -= item.quantity
            elif item.kind == "return":
                cost -= item.price
            elif item.kind == "change":
                old_quantity, old_cost = held[item.new_ticker]
                held[item.new_ticker] = (old_quantity + item.quantity, old_cost + cost)
                quantity = cost = Fraction(0)
            else:
                quantity += item.quantity
                cost += item.quantity * item.price
        elif item.buy:
            quantity += item.quantity
            cost += item.quantity * item.price + item.costs
        else:
            assert item.quantity <= quantity, "the generator never oversells"
            basis = cost * item.quantity / quantity
            value = item.quantity * item.price
            kind = CLASSES[item.ticker]
            result = value - item.costs - basis
            sales.append(Sale(item.day, BUCKETS[kind], kind == "acao", value, result, item.irrf))
            quantity -= item.quantity
            cost -= basis
        held[item.ticker] = (quantity, cost)
    return sales, {ticker: state for ticker, state in held.items() if state[0]}


def oracle_months(sales: list[Sale], last_year: int) -> dict[str, Month]:
    months = {}
    losses = dict.fromkeys(RATES, Fraction(0))
    carried = Fraction(0)
    for year in range(min((s.day.year for s in sales), default=last_year), last_year + 1):
        withheld = Fraction(0)  # not used by December is lost to the annual return
        for month in range(1, 13):
            own = [s for s in sales if (s.day.year, s.day.month) == (year, month)]
            if not own and not carried:
                continue
            limited = [s for s in own if s.limited]
            gain = sum((s.result for s in limited), Fraction(0))
            exempt = gain if gain > 0 and sum(s.value for s in limited) <= 20_000 else Fraction(0)
            tax = Fraction(0)
            for bucket, rate in RATES.items():
                result = sum((s.result for s in own if s.bucket == bucket), Fraction(0))
                result -= exempt if bucket == "comum" else 0
                used = min(max(result, Fraction(0)), losses[bucket])
                losses[bucket] += max(-result, Fraction(0)) - used
                tax += (max(result, Fraction(0)) - used) * rate
            withheld += sum((s.irrf for s in own), Fraction(0))
            offset = min(withheld, tax)
            withheld -= offset
            total = Fraction(math.floor((tax - offset + carried) * 100 + Fraction(1, 2)), 100)
            darf = total if total >= 10 else None
            carried = Fraction(0) if darf else total
            months[f"{year}-{month:02d}"] = Month(exempt, tax - offset, offset, darf, carried)
    return months


def portfolio(rng: random.Random) -> tuple[list[Trade], list[Event]]:
    """Random history that never sells more than is held on that day."""
    tickers = rng.sample(sorted(CLASSES), rng.choice([1, 2, 3, 5]))
    start = date(2025, rng.choice([1, 6, 11]), 3)
    span = rng.choice([5, 40, 400])
    held: dict[str, int] = defaultdict(int)
    trades, events = [], []
    for day in sorted({start + timedelta(rng.randint(0, span)) for _ in range(20)}):
        ticker = rng.choice(tickers)
        price = Fraction(rng.randint(1, 9000), 100)
        if held[ticker] > 1 and rng.random() < 0.15:
            kind = rng.choice(["split", "group", "bonus", "return", "change"])
            quantity = rng.randint(1, held[ticker] - 1)
            if kind == "return" and CLASSES[ticker] != "acao":
                continue
            if kind == "change":
                new = rng.choice([t for t in CLASSES if CLASSES[t] == "acao" and t != ticker])
                events.append(Event(kind, day, ticker, Fraction(quantity), Fraction(0), new))
                held[new] += quantity
                held[ticker] = 0
                continue
            cost = {"bonus": price, "return": Fraction(1, 100)}.get(kind, Fraction(0))
            events.append(Event(kind, day, ticker, Fraction(quantity), cost))
            held[ticker] += {"group": -quantity, "return": 0}.get(kind, quantity)
            continue
        for _ in range(rng.choice([1, 1, 2, 4])):
            buy = held[ticker] == 0 or rng.random() < 0.5
            quantity = rng.randint(1, 900) if buy else rng.randint(1, held[ticker])
            held[ticker] += quantity if buy else -quantity
            irrf = Fraction(0 if buy else rng.randint(0, 300), 100)
            costs = Fraction(rng.choice([0, rng.randint(1, 999)]), 100)
            price = Fraction(rng.randint(1, 9000), 100)
            broker = rng.choice(["XP", "Rico"])
            trades.append(Trade(day, ticker, buy, Fraction(quantity), price, costs, irrf, broker))
    return trades, events


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _operation(trade: Trade) -> Operation:
    return Operation(
        trade_date=trade.day,
        settlement_date=trade.day,
        ticker=trade.ticker,
        side=Side.BUY if trade.buy else Side.SELL,
        quantity=_decimal(trade.quantity),
        unit_price=_decimal(trade.price),
        costs=_decimal(trade.costs),
        irrf=_decimal(trade.irrf),
        source="oráculo",
        broker=trade.broker,
    )


def _event(event: Event) -> LedgerEvent:
    quantity = _decimal(event.quantity)
    if event.kind == "change":
        new_class = AssetClass(CLASSES[event.new_ticker])
        return TickerChange(event.day, event.ticker, event.new_ticker, quantity, "x", new_class)
    if event.kind == "return":
        return CapitalReturn(event.day, event.ticker, _decimal(event.price), "x")
    kind = {
        "split": EventKind.SPLIT,
        "group": EventKind.REVERSE_SPLIT,
        "bonus": EventKind.BONUS,
    }[event.kind]
    cost = _decimal(event.price) if event.kind == "bonus" else None
    delta = -quantity if event.kind == "group" else quantity
    return CorporateEvent(event.day, event.ticker, kind, delta, cost, "x")


def _same(value: Decimal, expected: Fraction) -> bool:
    return abs(Fraction(value) - expected) <= TOLERANCE


def _check_month(got: MonthlyAssessment, want: Month) -> None:
    assert _same(got.exempt, want.exempt)
    assert _same(got.tax_due, want.tax)
    assert _same(got.irrf_used, want.irrf)
    assert (Fraction(got.darf.amount) if got.darf else None) == want.darf
    assert Fraction(got.carryover) == want.carried


@pytest.mark.parametrize("seed", range(4))
def test_assessment_agrees_with_the_oracle(seed: int) -> None:
    rng = random.Random(seed)
    for _ in range(CASES_PER_SEED):
        trades, events = portfolio(rng)
        last_year = 2027
        day_sales, rest = oracle_day_trades(trades)
        swing_sales, held = oracle_positions(rest, events)
        expected = oracle_months(day_sales + swing_sales, last_year)

        overrides = {ticker: AssetClass(name) for ticker, name in CLASSES.items()}
        operations, _ = classify([_operation(t) for t in trades], overrides)
        ledger = build_ledger(operations, [_event(e) for e in events])
        years = assess_years(ledger.realized, last_year)
        months = {month.month: month for year in years.values() for month in year}

        assert set(months) == set(expected)
        for name, month in months.items():
            _check_month(month, expected[name])
            explain(ledger.realized, int(name[:4]), int(name[5:]))  # raises on any mismatch
        positions = {p.ticker: p for p in ledger.open_positions()}
        assert set(positions) == set(held)
        for ticker, (quantity, cost) in held.items():
            assert Fraction(positions[ticker].quantity) == quantity
            assert _same(positions[ticker].total_cost, cost)
