"""Entry points of the crypto calculation, shared by the commands and the web page."""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from b3_ir.domain.crypto import CryptoYear, assess_crypto
from b3_ir.domain.crypto_rules import FIRST_YEAR
from b3_ir.errors import B3IRError
from b3_ir.parsers.crypto_csv import parse_crypto_csv


def load_crypto_year(path: Path, year: int, today: date) -> CryptoYear:
    """Read a crypto CSV and assess ``year``; refusals raise ``B3IRError``."""
    return assess_crypto(parse_crypto_csv(path), year, today)


def crypto_years(
    files: Sequence[tuple[str, bytes]], today: date
) -> tuple[dict[int, CryptoYear], list[str]]:
    """Result of each year, and what could not be computed."""
    if not files:
        return {}, []
    if len(files) > 1:
        names = ", ".join(name for name, _ in files)
        return {}, [f"criptoativos: junte tudo em um arquivo só, em ordem de data ({names})"]
    name, content = files[0]
    label = name.replace("\\", "/").rpartition("/")[2]
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        path = Path(tmp) / "criptoativos.csv"
        path.write_bytes(content)
        try:
            rows = parse_crypto_csv(path)
        except B3IRError as exc:
            return {}, [f"{label}: {exc}"]
    last = max(row.date.year for row in rows)
    years: dict[int, CryptoYear] = {}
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
            years[year] = result
            refused += [item for item in result.set_apart if item not in refused]
    return years, refused
