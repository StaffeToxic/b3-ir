"""B3 option tickers: root, month letter (A-L call, M-X put), strike digits, suffixes."""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum

# The suffixes are the weekly series (W1 to W5) and the European style (E).
_OPTION = re.compile(r"[A-Z][A-Z0-9]{3}([A-X])[0-9]{1,4}(?:W[1-5])?E?")


class OptionType(StrEnum):
    CALL = "opcao_compra"
    PUT = "opcao_venda"


def is_option(ticker: str) -> bool:
    return _OPTION.fullmatch(ticker) is not None


def expiry_month(ticker: str, opened: date) -> tuple[int, int]:
    """First (year, month) from ``opened`` on that matches the month letter.

    The code has no year: B3 reuses it, so a later expiry cannot be excluded.
    """
    match = _OPTION.fullmatch(ticker)
    if match is None:
        raise ValueError(f"não é um código de opção: {ticker!r}")
    month = (ord(match.group(1)) - ord("A")) % 12 + 1
    return opened.year + (month < opened.month), month


def option_type(ticker: str) -> OptionType:
    match = _OPTION.fullmatch(ticker)
    if match is None:
        raise ValueError(f"não é um código de opção: {ticker!r}")
    return OptionType.CALL if match.group(1) <= "L" else OptionType.PUT
