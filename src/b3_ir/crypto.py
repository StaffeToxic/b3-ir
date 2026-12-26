"""Entry point of the crypto calculation, shared by the command and the web page."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from b3_ir.domain.crypto import CryptoYear, assess_crypto
from b3_ir.parsers.crypto_csv import parse_crypto_csv


def load_crypto_year(path: Path, year: int, today: date) -> CryptoYear:
    """Read a crypto CSV and assess ``year``; refusals raise ``B3IRError``."""
    return assess_crypto(parse_crypto_csv(path), year, today)
