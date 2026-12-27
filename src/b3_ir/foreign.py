"""Investments abroad, from the files to the result: shared by the CLI and the web page."""

from __future__ import annotations

import tempfile
from collections.abc import Iterable, Sequence
from datetime import date
from hashlib import sha256
from pathlib import Path

from b3_ir.domain.foreign import FIRST_YEAR, STATED, ForeignRow, ForeignYear, foreign_year
from b3_ir.errors import B3IRError
from b3_ir.parsers.csv_foreign import parse_foreign_csv
from b3_ir.ptax import load_ptax


def load_foreign(paths: Iterable[str | Path]) -> list[ForeignRow]:
    rows: list[ForeignRow] = []
    seen: dict[str, str] = {}
    for path in map(Path, paths):
        found = parse_foreign_csv(path)
        digest = sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            raise B3IRError(f"{path.name} é igual a {seen[digest]}; envie só um deles")
        seen[digest] = path.name
        rows += found
    if not rows:
        raise B3IRError("não há nenhuma linha de investimento no exterior no arquivo")
    return rows


def foreign_years(rows: Sequence[ForeignRow], today: date) -> list[int]:
    """The years that can be computed.

    A stated balance starts the year after it, and an asset kept without trades still goes in
    the return, so the list reaches the last finished year.
    """
    stated = [row for row in rows if row.kind in STATED]
    others = [row for row in rows if row.kind not in STATED]
    first = max((row.date.year + 1 for row in stated), default=0)
    if not first:
        first = min(row.date.year for row in others)
    last = max([first, today.year - 1, *(row.cash_date.year for row in others)])
    return list(range(max(first, FIRST_YEAR), last + 1))


def foreign_results(
    files: Sequence[tuple[str, bytes]], today: date
) -> tuple[dict[int, ForeignYear], list[str]]:
    """Result of each year, and what could not be computed."""
    if not files:
        return {}, []
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        paths = []
        for number, (name, content) in enumerate(files):
            # One folder for each: two folders may have files of the same name.
            path = Path(tmp) / str(number) / name.replace("\\", "/").rpartition("/")[2]
            path.parent.mkdir()
            path.write_bytes(content)
            paths.append(path)
        try:
            rows = load_foreign(paths)
        except B3IRError as exc:
            return {}, [f"investimentos no exterior: {exc}"]
    years: dict[int, ForeignYear] = {}
    refused: list[str] = []
    for year in foreign_years(rows, today):
        try:
            years[year] = foreign_year(rows, load_ptax(), year, today)
        except B3IRError as exc:
            # The next years start from this one, and would only repeat the reason.
            refused.append(f"investimentos no exterior em {year}: {exc}")
            break
    return years, refused


def foreign_report(paths: Iterable[str | Path], year: int, today: date) -> ForeignYear:
    return foreign_year(load_foreign(paths), load_ptax(), year, today)
