"""One replay of everything: options first, then the positions of the other assets."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date

from b3_ir.domain.future_entries import FutureEntry
from b3_ir.domain.futures import settle_futures
from b3_ir.domain.models import (
    AssetClass,
    LedgerEvent,
    Operation,
    OptionEvent,
    Position,
    Side,
    TradeType,
)
from b3_ir.domain.options import settle_options
from b3_ir.domain.positions import PositionLedger, RealizedResult, build_positions
from b3_ir.money import ZERO
from b3_ir.rules import UNVERIFIED


def _exercise_day_warnings(
    exercises: Sequence[Operation], others: Sequence[Operation], until: date | None
) -> list[str]:
    """Spot trades of the underlying, on the opposite side, on the day of an exercise.

    IN RFB 1.585/2015, art. 60, II measures the gain of the exercise against the spot
    trade "na data do exercício"; here that trade goes through the average cost with
    any older shares, and a sale may use the R$ 20 mil exemption.
    """
    traded = {
        (op.trade_date, op.ticker, op.side)
        for op in others
        if until is None or op.trade_date <= until
    }
    days = {
        (op.trade_date, op.ticker)
        for op in exercises
        if (op.trade_date, op.ticker, Side.SELL if op.side is Side.BUY else Side.BUY) in traded
    }
    return [
        f"{UNVERIFIED}: {ticker} em {day:%d/%m/%Y}: há exercício de opção e negócio à vista no "
        "mesmo dia. O b3-ir usa o custo médio, sem casar os dois; a IN RFB 1.585/2015 (art. 60, "
        "II) pode exigir outro resultado, sem a isenção de R$ 20 mil. Confira com um contador"
        for day, ticker in sorted(days)
    ]


def _unknown_cost_results(operations: Sequence[Operation]) -> list[RealizedResult]:
    """Results of tickers whose average cost is unknown.

    Day trades do not depend on it and are computed. A swing sale keeps its value,
    because the R$ 20 mil limit is on every stock sale of the month, but no result.
    """
    results = build_positions([op for op in operations if op.trade_type is TradeType.DAY]).realized
    results.extend(
        RealizedResult(
            op.trade_date,
            op.ticker,
            op.asset_class,
            TradeType.SWING,
            op.gross_value,
            ZERO,
            ZERO,
            unknown_cost=True,
        )
        for op in operations
        if op.trade_type is TradeType.SWING and op.side is Side.SELL and op.asset_class
    )
    return results


def build_ledger(
    operations: Sequence[Operation],
    events: Iterable[LedgerEvent] = (),
    until: date | None = None,
) -> PositionLedger:
    """Replay classified operations and events up to ``until``.

    Options settle first because an exercise becomes a trade of the underlying. Only
    the holder's open options become positions: the writer owes them, does not own them.
    """
    events = list(events)
    unknown = [op for op in operations if op.unknown_cost]
    operations = [op for op in operations if not op.unknown_cost]
    options = [op for op in operations if op.asset_class is AssetClass.OPTION]
    others = [op for op in operations if op.asset_class is not AssetClass.OPTION]
    outcome = settle_options(
        [op for op in options if until is None or op.trade_date <= until],
        [
            event
            for event in events
            if isinstance(event, OptionEvent) and (until is None or event.date <= until)
        ],
    )
    ledger = build_positions(
        [*others, *outcome.exercises],
        [event for event in events if not isinstance(event, OptionEvent | FutureEntry)],
        until,
    )
    for held in outcome.open:
        if held.quantity > ZERO:
            ledger.positions[held.ticker] = Position(
                held.ticker, AssetClass.OPTION, held.quantity, held.total_premium
            )
    futures = settle_futures(
        event
        for event in events
        if isinstance(event, FutureEntry) and (until is None or event.date <= until)
    )
    ledger.realized.extend(outcome.realized)
    ledger.realized.extend(futures.realized)
    ledger.realized.extend(
        _unknown_cost_results([op for op in unknown if until is None or op.trade_date <= until])
    )
    ledger.realized.sort(key=lambda r: (r.date, r.ticker, r.trade_type))
    ledger.warnings.extend(outcome.warnings)
    ledger.warnings.extend(futures.warnings)
    ledger.warnings.extend(_exercise_day_warnings(outcome.exercises, others, until))
    return ledger
