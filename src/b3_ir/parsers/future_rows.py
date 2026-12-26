"""Futures: rows of the manual CSV and trades listed in B3's statement (specs/013-futures)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from b3_ir.domain.future_entries import FutureEntry, FutureEntryKind
from b3_ir.money import ZERO, parse_number


@dataclass(frozen=True, slots=True)
class FutureTrade:
    """A trade in Negociação, which has the price and not the adjustment of the day."""

    date: date
    ticker: str


def parse_future_row(row: dict[str, str], kind: str, day: date, source: str) -> FutureEntry:
    """Parse one row whose values are stripped and whose keys are lowercase."""
    if row.get("quantidade") and parse_number(row["quantidade"]) != ZERO:
        raise ValueError(f"{kind} não usa a coluna quantidade; deixe-a vazia")
    if not row.get("preco"):
        raise ValueError(f"{kind} exige o ajuste em reais na coluna preco, negativo se foi débito")
    return FutureEntry(
        date=day,
        ticker=row["ticker"].upper(),
        kind=FutureEntryKind(kind),
        amount=parse_number(row["preco"]),
        costs=parse_number(row["custos"]) if row.get("custos") else ZERO,
        irrf=parse_number(row["irrf"]) if row.get("irrf") else ZERO,
        source=source,
        broker=row.get("corretora") or None,
    )


def missing_futures(trades: Iterable[FutureTrade], entries: Sequence[FutureEntry]) -> list[str]:
    """Days with trades in the statement and no row in the CSV: the result is unknown."""
    typed = {(entry.ticker, entry.date) for entry in entries}
    missing: dict[str, set[date]] = {}
    for trade in trades:
        if (trade.ticker, trade.date) not in typed:
            missing.setdefault(trade.ticker, set()).add(trade.date)
    return [
        f"{ticker}: o extrato da B3 mostra negócios de contrato futuro sem o ajuste, em "
        f"{', '.join(f'{day:%d/%m/%Y}' for day in sorted(days))}. Lance no CSV os ajustes das "
        "notas de corretagem desses dias (tipos futuro_ajuste, futuro_encerramento e "
        "futuro_day_trade)"
        for ticker, days in sorted(missing.items())
    ]
