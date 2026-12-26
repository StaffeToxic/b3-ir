"""Investments abroad on the page (specs/011)."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from b3_ir.domain.foreign import OUT_OF_SCOPE, foreign_year
from b3_ir.errors import B3IRError
from b3_ir.foreign import foreign_years, load_foreign
from b3_ir.ptax import load_ptax
from b3_ir.report.foreign_text import LOSS_FIELD, TYPE_NOTE
from b3_ir.report.json_out import to_jsonable


def foreign_results(
    uploads: list[tuple[str, bytes]], today: date
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Result of each year, and what could not be computed."""
    if not uploads:
        return {}, []
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        paths = []
        for number, (name, content) in enumerate(uploads):
            # One folder for each: two folders may have files of the same name.
            path = Path(tmp) / str(number) / name.replace("\\", "/").rpartition("/")[2]
            path.parent.mkdir()
            path.write_bytes(content)
            paths.append(path)
        try:
            rows = load_foreign(paths)
        except B3IRError as exc:
            return {}, [f"investimentos no exterior: {exc}"]
    years: dict[int, dict[str, Any]] = {}
    refused: list[str] = []
    for year in foreign_years(rows, today):
        try:
            result = foreign_year(rows, load_ptax(), year, today)
        except B3IRError as exc:
            # The next years start from this one, and would only repeat the reason.
            refused.append(f"investimentos no exterior em {year}: {exc}")
            break
        years[year] = {
            **to_jsonable(result),
            "campo_perdas": LOSS_FIELD,
            "notas": [TYPE_NOTE, f"Atenção: {OUT_OF_SCOPE}."],
        }
    return years, refused
