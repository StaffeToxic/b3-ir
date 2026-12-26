"""Crypto files on the page: told apart by their header and computed on their own (specs/012)."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from b3_ir.domain.crypto import assess_crypto
from b3_ir.domain.crypto_rules import FIRST_YEAR
from b3_ir.errors import B3IRError
from b3_ir.parsers.crypto_csv import parse_crypto_csv
from b3_ir.report.crypto_text import crypto_json


def is_crypto_file(name: str, content: bytes) -> bool:
    """The file of the exchange has ``ticker``; this one has ``ativo`` and ``local``."""
    if not name.lower().endswith(".csv"):
        return False
    header = content.lstrip(b"\xef\xbb\xbf").splitlines()[:1]
    columns = header[0].decode("latin-1").lower().replace(";", ",").split(",") if header else []
    names = {column.strip(' "') for column in columns}
    return {"ativo", "local"} <= names and "ticker" not in names


def crypto_years(
    uploads: list[tuple[str, bytes]], today: date
) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Result of each year, and what could not be computed."""
    if not uploads:
        return {}, []
    if len(uploads) > 1:
        names = ", ".join(name for name, _ in uploads)
        return {}, [f"criptoativos: junte tudo em um arquivo só, em ordem de data ({names})"]
    name, content = uploads[0]
    label = name.replace("\\", "/").rpartition("/")[2]
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        path = Path(tmp) / "criptoativos.csv"
        path.write_bytes(content)
        try:
            rows = parse_crypto_csv(path)
        except B3IRError as exc:
            return {}, [f"{label}: {exc}"]
    last = max(row.date.year for row in rows)
    years: dict[int, dict[str, Any]] = {}
    refused: list[str] = []
    # An asset kept without sales still goes in the return of each finished year.
    for year in range(max(FIRST_YEAR, rows[0].date.year), max(last, today.year - 1) + 1):
        try:
            result = assess_crypto(rows, year, today)
        except B3IRError as exc:
            # The next years start from this one, and would only repeat the reason.
            refused.append(f"{label}: {exc}")
            break
        if result.months or result.holdings or result.set_apart:
            years[year] = crypto_json(result)
            refused += [item for item in result.set_apart if item not in refused]
    return years, refused
