"""Files with a calculation of their own, told apart by their header (specs/011, 012 and 015)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path

from b3_ir.crypto import crypto_years
from b3_ir.domain.crypto import CryptoMonth, CryptoYear
from b3_ir.domain.foreign import ForeignYear
from b3_ir.foreign import foreign_results
from b3_ir.inputs import input_files, load_inputs
from b3_ir.overview import Overview


class OwnFile(Enum):
    CRYPTO = "cripto"
    FOREIGN = "exterior"


def own_file(name: str, content: bytes) -> OwnFile | None:
    """None for the files of the exchange, which have a ``ticker`` column when they are CSV."""
    if not name.lower().endswith(".csv"):
        return None
    header = content.lstrip(b"\xef\xbb\xbf").splitlines()[:1]
    columns = header[0].decode("latin-1").lower().replace(";", ",").split(",") if header else []
    names = {column.strip(' "') for column in columns}
    if "ativo" not in names or "ticker" in names:
        return None
    if "local" in names:
        return OwnFile.CRYPTO
    return OwnFile.FOREIGN if "moeda" in names else None


@dataclass(frozen=True)
class OwnResults:
    """Crypto assets and investments abroad, by year; empty without files of them."""

    crypto: dict[int, CryptoYear] = field(default_factory=dict)
    foreign: dict[int, ForeignYear] = field(default_factory=dict)
    unsupported: list[str] = field(default_factory=list)

    @property
    def years(self) -> set[int]:
        return {*self.crypto, *self.foreign}

    @property
    def crypto_months(self) -> list[CryptoMonth]:
        return [month for year in self.crypto.values() for month in year.months]


def own_results(files: Sequence[tuple[str, bytes]], today: date) -> OwnResults:
    """Compute the files that ``own_file`` recognizes; the others are left out."""
    kinds = [(own_file(*item), item) for item in files]
    crypto, refused = crypto_years([f for kind, f in kinds if kind is OwnFile.CRYPTO], today)
    foreign, others = foreign_results([f for kind, f in kinds if kind is OwnFile.FOREIGN], today)
    return OwnResults(crypto, foreign, [*refused, *others])


def load_overview(entries: Sequence[str | Path], today: date) -> tuple[Overview, OwnResults]:
    """Everything in the entries; what fails in any file is in ``inputs.unsupported``."""
    own: list[tuple[str, bytes]] = []
    others: list[Path] = []
    for path in input_files(entries):
        try:
            content = path.read_bytes() if path.suffix.lower() == ".csv" else b""
        except OSError:
            content = b""  # load_inputs reports it
        if own_file(path.name, content):
            own.append((path.name, content))
        else:
            others.append(path)
    results = own_results(own, today)
    inputs = load_inputs(others)
    inputs.unsupported.extend(results.unsupported)
    return Overview.build(inputs, today), results
