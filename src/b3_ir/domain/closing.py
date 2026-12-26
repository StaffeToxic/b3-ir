"""What one year leaves to the next, as rows of the manual CSV (specs/009-year-tools)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from b3_ir.domain.assessment import closing_carry
from b3_ir.domain.future_entries import FutureEntry, FutureEntryKind
from b3_ir.domain.futures import settle_futures
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import (
    AssetClass,
    LedgerEvent,
    OpeningPosition,
    Operation,
    OptionEvent,
    PriorBalance,
)
from b3_ir.domain.options import settle_options
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO


@dataclass(frozen=True, slots=True)
class ClosingRow:
    date: date
    kind: str
    ticker: str
    quantity: Decimal | None
    price: Decimal
    broker: str = ""


@dataclass(frozen=True, slots=True)
class YearClosing:
    year: int
    rows: tuple[ClosingRow, ...]
    warnings: tuple[str, ...]


def close_year(
    operations: Sequence[Operation],
    events: Sequence[LedgerEvent],
    prior: Sequence[PriorBalance],
    unsupported: Sequence[str],
    year: int,
    today: date,
) -> YearClosing:
    """Positions, losses and tax below the minimum at the end of ``year``."""
    end = date(year, 12, 31)
    label = f"fechamento de {year}"
    if today <= end:
        raise UnsupportedOperationError(label, "o ano ainda não terminou")
    stated = [event.date for event in events if isinstance(event, OpeningPosition)]
    if later := [day for day in (*stated, *(item.date for item in prior)) if day > end]:
        raise UnsupportedOperationError(
            label, f"há um saldo informado para depois dele, em {min(later):%d/%m/%Y}"
        )
    ledger = build_ledger(operations, events, until=end)
    rows = [
        ClosingRow(
            end, "saldo_inicial", held.ticker, held.quantity, held.total_cost / held.quantity
        )
        for held in ledger.open_positions()
        if held.asset_class is not AssetClass.OPTION
    ]
    # An open future has no cost, but its adjustments so far count when it is closed. The
    # costs go inside the amount, because the file has no column for them.
    futures = settle_futures(e for e in events if isinstance(e, FutureEntry) and e.date <= end)
    rows += [
        ClosingRow(
            end,
            FutureEntryKind.ADJUSTMENT.value,
            held.ticker,
            None,
            held.adjustments - held.costs,
            held.broker,
        )
        for held in futures.open
    ]
    carry = closing_carry(ledger.realized, year, prior)
    rows += [
        ClosingRow(end, "prejuizo_anterior", bucket.upper(), None, amount)
        for bucket, amount in carry.losses
        if amount > ZERO
    ]
    if carry.tax_below_minimum > ZERO:
        rows.append(ClosingRow(end, "imposto_acumulado", "", None, carry.tax_below_minimum))
    warnings = [w for w in ledger.warnings if "direito(s) comprado(s)" in w]
    # Written options are not positions of the ledger, and they are open all the same.
    options = [
        held.ticker
        for held in settle_options(
            [o for o in operations if o.asset_class is AssetClass.OPTION and o.trade_date <= end],
            [e for e in events if isinstance(e, OptionEvent) and e.date <= end],
        ).open
        if held.quantity != ZERO
    ]
    if options:
        warnings.append(
            f"opções em aberto no fim de {year} ({', '.join(options)}) não cabem neste arquivo: "
            f"envie também os negócios delas junto com os arquivos de {year + 1}"
        )
    if unsupported:
        warnings.append(
            "há itens fora do cálculo, e o saldo pode estar errado; resolva-os antes de usar este "
            "arquivo"
        )
    return YearClosing(year, tuple(rows), tuple(warnings))
