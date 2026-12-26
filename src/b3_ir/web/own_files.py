"""Files with a calculation of their own, told apart by their header (specs/011 and 012)."""

from __future__ import annotations

from enum import Enum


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
