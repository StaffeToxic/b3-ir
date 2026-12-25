"""One replay of everything: options first, then the positions of the other assets."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date

from b3_ir.domain.models import AssetClass, LedgerEvent, Operation, OptionEvent, Position
from b3_ir.domain.options import settle_options
from b3_ir.domain.positions import PositionLedger, build_positions
from b3_ir.money import ZERO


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
        [event for event in events if not isinstance(event, OptionEvent)],
        until,
    )
    for held in outcome.open:
        if held.quantity > ZERO:
            ledger.positions[held.ticker] = Position(
                held.ticker, AssetClass.OPTION, held.quantity, held.total_premium
            )
    ledger.realized.extend(outcome.realized)
    ledger.realized.sort(key=lambda r: (r.date, r.ticker, r.trade_type))
    ledger.warnings.extend(outcome.warnings)
    return ledger
