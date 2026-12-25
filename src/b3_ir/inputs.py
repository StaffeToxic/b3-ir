"""Load every supported input file into one set of operations, events and income.

Shared by the CLI and the local web interface, so both compute the same result.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from b3_ir.catalog import load_catalog
from b3_ir.domain.classify import asset_class_of, classify
from b3_ir.domain.models import (
    AssetClass,
    IncomeEntry,
    LedgerEvent,
    OpeningPosition,
    Operation,
    OptionEvent,
    PriorLoss,
    TickerChange,
)
from b3_ir.errors import B3IRError, ParseError, UnsupportedOperationError
from b3_ir.parsers.b3_statements import parse_b3_statement
from b3_ir.parsers.csv_ops import parse_operations_csv
from b3_ir.parsers.dedup import deduplicate
from b3_ir.parsers.sinacor import parse_sinacor
from b3_ir.rules import UNVERIFIED


@dataclass
class Inputs:
    operations: list[Operation] = field(default_factory=list)
    statement_operations: list[Operation] = field(default_factory=list)
    events: list[LedgerEvent] = field(default_factory=list)
    prior_losses: list[PriorLoss] = field(default_factory=list)
    income: list[IncomeEntry] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def classified(self) -> list[Operation]:
        """Operations with asset class and trade type; classification warnings recorded."""
        operations, warnings = classify(self.operations, load_catalog().asset_classes)
        self.warnings.extend(w for w in warnings if w not in self.warnings)
        return operations


def _files(entries: Sequence[str | Path]) -> list[Path]:
    files: list[Path] = []
    for entry in entries:
        path = Path(entry)
        if path.is_dir():
            files.extend(sorted(p for p in path.rglob("*") if p.is_file()))
        elif path.is_file():
            files.append(path)
        else:
            raise B3IRError(f"entrada não encontrada: {entry}")
    return files


def load_inputs(entries: Sequence[str | Path]) -> Inputs:
    inputs = Inputs()
    for path in _files(entries):
        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                parsed = parse_operations_csv(path)
                inputs.operations.extend(parsed.operations)
                inputs.events.extend(parsed.events)
                inputs.prior_losses.extend(parsed.prior_losses)
                continue
            if suffix == ".pdf":
                # Notes carry no broker id in correpy; the folder name stands for it.
                notes = parse_sinacor(path, broker=path.parent.name)
                inputs.operations.extend(notes.operations)
                inputs.unsupported.extend(notes.unsupported)
                continue
            if suffix == ".xlsx":
                statement = parse_b3_statement(path)
                inputs.statement_operations.extend(statement.operations)
                inputs.events.extend(statement.events)
                inputs.income.extend(statement.income)
                inputs.unsupported.extend(statement.unsupported)
                inputs.warnings.extend(statement.warnings)
                continue
        except ParseError as exc:
            # One bad file must not hide the others (spec, edge cases).
            inputs.unsupported.append(str(exc))
            continue
        inputs.ignored.append(path.name)
    # Notes and the manual CSV carry costs; the statement copy of the same trade goes.
    inputs.operations, report = deduplicate(inputs.operations, inputs.statement_operations)
    inputs.statement_operations = []
    inputs.warnings.extend(report)
    _drop_unsupported(inputs)
    return inputs


def _drop_unsupported(inputs: Inputs) -> None:
    """Move assets b3-ir cannot compute to ``unsupported``, keeping the others.

    One unsupported ticker must not hide the result of the rest, and its trades,
    events and income must not be half-computed either.
    """
    catalog = load_catalog()
    classes: dict[str, AssetClass] = {}
    heuristics: dict[str, str | None] = {}
    refused: dict[str, str] = {}
    tickers = {op.ticker for op in inputs.operations}
    tickers |= {event.ticker for event in inputs.events}
    tickers |= {event.new_ticker for event in inputs.events if isinstance(event, TickerChange)}
    tickers |= {
        event.underlying
        for event in inputs.events
        if isinstance(event, OptionEvent) and event.underlying
    }
    tickers |= {entry.ticker for entry in inputs.income}
    for ticker in sorted(tickers):
        try:
            classes[ticker], heuristics[ticker] = asset_class_of(
                ticker, catalog.asset_classes, catalog.refused
            )
        except UnsupportedOperationError as exc:
            refused[ticker] = str(exc)
    for event in inputs.events:
        if classes.get(event.ticker) is AssetClass.OPTION and not isinstance(event, OptionEvent):
            # Dropping only the event would turn the later sales into a written option.
            refused[event.ticker] = str(
                UnsupportedOperationError(
                    event.ticker, f"{event.source}: evento de carteira não se aplica a opção"
                )
            )
    _refuse_linked(inputs.events, refused)
    inputs.unsupported.extend(refused.values())
    inputs.operations = [op for op in inputs.operations if op.ticker not in refused]
    inputs.events = [
        _with_class(event, classes, heuristics, inputs.warnings)
        for event in inputs.events
        if event.ticker not in refused
    ]
    kept: list[IncomeEntry] = []
    for entry in inputs.income:
        if entry.ticker in refused:
            continue
        if classes[entry.ticker] is AssetClass.BDR:
            # The exemptions of Leis 9.249/1995 and 11.033/2004 do not cover it.
            inputs.unsupported.append(
                f"{entry.source}: rendimento de BDR ({entry.ticker}) vem do exterior e não é "
                "isento; não calculado"
            )
            continue
        kept.append(entry)
    inputs.income = kept


def _refuse_linked(events: Sequence[LedgerEvent], refused: dict[str, str]) -> None:
    """Extend the refusal to assets whose cost depends on a refused one."""
    links = [
        (event.ticker, event.new_ticker, "troca de ticker")
        for event in events
        if isinstance(event, TickerChange)
    ] + [
        (event.ticker, event.underlying, "exercício de opção")
        for event in events
        if isinstance(event, OptionEvent) and event.underlying
    ]
    for _ in links:  # a chain of n links needs at most n passes
        for first, second, kind in links:
            for ticker, other in ((first, second), (second, first)):
                if other in refused and ticker not in refused:
                    reason = f"{kind} com {other}, que não é suportado"
                    refused[ticker] = str(UnsupportedOperationError(ticker, reason))


def _with_class(
    event: LedgerEvent,
    classes: dict[str, AssetClass],
    heuristics: dict[str, str | None],
    warnings: list[str],
) -> LedgerEvent:
    """Fill the asset class of events that open a position, recording doubts about it."""
    if isinstance(event, OpeningPosition):
        ticker = event.ticker
        event = replace(event, asset_class=classes[ticker])
    elif isinstance(event, TickerChange):
        ticker = event.new_ticker
        event = replace(event, new_asset_class=classes[ticker])
        old_class, new_class = classes[event.ticker], classes[ticker]
        if old_class is not new_class:
            warnings.append(
                f"{UNVERIFIED}: troca de {event.ticker} ({old_class}) por {ticker} ({new_class}): "
                "a manutenção do custo entre classes diferentes não foi confirmada"
            )
    elif isinstance(event, OptionEvent) and event.underlying:
        ticker = event.underlying
        event = replace(event, underlying_class=classes[ticker])
    else:
        return event
    warning = heuristics[ticker]
    if warning and warning not in warnings:
        warnings.append(warning)
    return event
