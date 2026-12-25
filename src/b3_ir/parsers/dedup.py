"""Deduplication of what the input files repeat (FR-004).

Files of one kind may overlap: the same CSV sent twice, or two B3 statements whose
periods share days. Rows repeated inside one file are real, so for each row the merge
keeps the largest count found in a single file, not the sum.

A trade can also appear in a brokerage note (with costs and IRRF) and again in the B3
trading statement (without them). The note wins; the statement copy is dropped.
Matching is by (trade date, ticker, side, quantity, unit price), counting repeats,
so two identical trades in the note cancel two in the statement, not all of them.
The broker is not part of the key: notes take it from the folder name and the
statement from its own "Instituição" column, which need not be spelled the same.
What is left is compared by the day's total, because one source may list each
execution and the other the whole order.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import TypeVar

from b3_ir.domain.models import CorporateEvent, LedgerEvent, Operation, Side
from b3_ir.money import CENT, ZERO

TradeKey = tuple[date, str, Side, Decimal, Decimal]
_DayKey = tuple[date, str, Side]
T = TypeVar("T")

# The user types the ex date; the statement has the credit date, some days later.
EVENT_WINDOW = timedelta(days=30)


def trade_key(op: Operation) -> TradeKey:
    return (op.trade_date, op.ticker, op.side, op.quantity, op.unit_price)


def _day_key(op: Operation) -> _DayKey:
    return (op.trade_date, op.ticker, op.side)


def merge_files(per_file: Iterable[Sequence[T]]) -> tuple[list[T], int]:
    """Join the rows of files of one kind; return them and how many were repeated.

    Rows are equal when everything but ``source`` (file and line) is equal.
    """
    kept: list[T] = []
    dropped = 0
    most: Counter[Hashable] = Counter()
    for rows in per_file:
        count: Counter[Hashable] = Counter()
        for row in rows:
            key = replace(row, source="")  # type: ignore[type-var]
            count[key] += 1
            if count[key] > most[key]:
                most[key] = count[key]
                kept.append(row)
            else:
                dropped += 1
    return kept, dropped


def _total(ops: Sequence[Operation]) -> tuple[Decimal, Decimal]:
    return (
        sum((op.quantity for op in ops), ZERO),
        sum((op.gross_value for op in ops), ZERO),
    )


def deduplicate(
    primary: Sequence[Operation], statement: Sequence[Operation]
) -> tuple[list[Operation], list[str]]:
    """Return primary + statement trades not already in primary, and a report."""
    available = Counter(trade_key(op) for op in primary)
    left: dict[_DayKey, list[Operation]] = defaultdict(list)
    dropped = 0
    for op in statement:
        key = trade_key(op)
        if available[key] > 0:
            available[key] -= 1
            dropped += 1
        else:
            left[_day_key(op)].append(op)

    unmatched: dict[_DayKey, list[Operation]] = defaultdict(list)
    for op in primary:
        if available[trade_key(op)] > 0:
            available[trade_key(op)] -= 1
            unmatched[_day_key(op)].append(op)

    kept: list[Operation] = list(primary)
    conflicts: list[str] = []
    for day_key, ops in left.items():
        others = unmatched.get(day_key, [])
        if others:
            quantity, value = _total(ops)
            other_quantity, other_value = _total(others)
            # Average prices may be rounded to the cent in one of the sources.
            if quantity == other_quantity and abs(value - other_value) <= quantity * CENT:
                dropped += len(ops)
                continue
            day, ticker, side = day_key
            label = "compra" if side is Side.BUY else "venda"
            conflicts.append(
                f"{label} de {ticker} em {day:%d/%m/%Y}: as notas ou o CSV têm "
                f"{other_quantity} e o extrato da B3 tem {quantity} a mais, sem coincidir; os dois "
                "foram somados. Se for o mesmo negócio, corrija ou retire um deles"
            )
        kept.extend(ops)
    report = (
        [f"{dropped} negócio(s) do extrato da B3 já estavam nas notas e foram ignorados"]
        if dropped
        else []
    )
    return kept, report + conflicts


def deduplicate_events(
    typed: Sequence[LedgerEvent], statement: Sequence[CorporateEvent]
) -> tuple[list[LedgerEvent], list[str]]:
    """Return the typed events and the statement events that do not repeat them."""
    available = [event for event in typed if isinstance(event, CorporateEvent)]
    kept: list[LedgerEvent] = list(typed)
    report: list[str] = []
    for event in statement:
        near = [
            other
            for other in available
            if (other.ticker, other.kind) == (event.ticker, event.kind)
            and abs(other.date - event.date) <= EVENT_WINDOW
        ]
        same = next((o for o in near if o.quantity_delta == event.quantity_delta), None)
        if same is not None:
            available.remove(same)
            report.append(
                f"{event.kind} de {event.ticker}: usado o do CSV ({same.date:%d/%m/%Y}); o do "
                f"extrato da B3 ({event.date:%d/%m/%Y}) foi ignorado"
            )
            continue
        if near:
            report.append(
                f"{event.kind} de {event.ticker}: o CSV e o extrato da B3 têm quantidades "
                "diferentes em datas próximas; os dois foram aplicados. Se for o mesmo evento, "
                "corrija a quantidade no CSV"
            )
        kept.append(event)
    return kept, report
