"""Load every supported input file into one set of operations, events and income.

Shared by the CLI and the local web interface, so both compute the same result.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from b3_ir.catalog import load_catalog
from b3_ir.domain.classify import asset_class_of, classify
from b3_ir.domain.models import AssetClass, CorporateEvent, IncomeEntry, Operation
from b3_ir.errors import B3IRError, ParseError, UnsupportedOperationError
from b3_ir.parsers.b3_statements import parse_b3_statement
from b3_ir.parsers.csv_ops import parse_operations_csv
from b3_ir.parsers.dedup import deduplicate
from b3_ir.parsers.sinacor import parse_sinacor


@dataclass
class Inputs:
    operations: list[Operation] = field(default_factory=list)
    statement_operations: list[Operation] = field(default_factory=list)
    events: list[CorporateEvent] = field(default_factory=list)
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
    refused: dict[str, str] = {}
    tickers = {op.ticker for op in inputs.operations}
    tickers |= {event.ticker for event in inputs.events}
    tickers |= {entry.ticker for entry in inputs.income}
    for ticker in sorted(tickers):
        try:
            classes[ticker], _ = asset_class_of(ticker, catalog.asset_classes, catalog.refused)
        except UnsupportedOperationError as exc:
            refused[ticker] = str(exc)
    inputs.unsupported.extend(refused.values())
    inputs.operations = [op for op in inputs.operations if op.ticker not in refused]
    inputs.events = [event for event in inputs.events if event.ticker not in refused]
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
