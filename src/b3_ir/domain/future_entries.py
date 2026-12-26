"""Rows of futures contracts, as the investor copies them from the brokerage note.

The note already has the result of each day in reais, so no settlement price is needed.
See specs/013-futures/spec.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir.money import ZERO

# Contracts whose official specification was read at b3.com.br.
CONTRACTS = {
    "WIN": "mini-índice",
    "IND": "índice cheio",
    "WDO": "minidólar",
    "DOL": "dólar cheio",
}
# B3, Manual de Procedimentos Operacionais de Negociação, "Contratos futuros": three
# characters of the contract, one of the month and two of the year.
_MONTHS = "FGHJKMNQUVXZ"
_CODE = re.compile(rf"({'|'.join(CONTRACTS)})([{_MONTHS}])(\d{{2}})")


class FutureEntryKind(StrEnum):
    DAY_TRADE = "futuro_day_trade"
    ADJUSTMENT = "futuro_ajuste"
    PARTIAL_CLOSE = "futuro_parcial"
    CLOSE = "futuro_encerramento"


def is_future(ticker: str) -> bool:
    return _CODE.fullmatch(ticker) is not None


def expiry_month(ticker: str) -> tuple[int, int]:
    """(year, month) in which the contract expires: WINZ26 -> (2026, 12)."""
    match = _CODE.fullmatch(ticker)
    if match is None:
        raise ValueError(
            f"contrato futuro desconhecido: {ticker!r}; use o código completo, como WINZ26. "
            f"Só são calculados {', '.join(CONTRACTS)}"
        )
    return 2000 + int(match[3]), _MONTHS.index(match[2]) + 1


@dataclass(frozen=True, slots=True)
class FutureEntry:
    """One row: ``amount`` is in reais, negative when it was debited.

    DAY_TRADE: result of the day trades of the day. ADJUSTMENT: adjustment of the day of a
    position still open. CLOSE: last adjustment, on the day the whole position ends.
    PARTIAL_CLOSE: how much of the adjustments and costs already entered belongs to the
    contracts closed that day; it moves money out of the open position and adds none.
    """

    date: date
    ticker: str
    kind: FutureEntryKind
    amount: Decimal
    costs: Decimal
    irrf: Decimal
    source: str
    broker: str | None = None

    def __post_init__(self) -> None:
        for name, value in (("ajuste", self.amount), ("custos", self.costs), ("irrf", self.irrf)):
            if not isinstance(value, Decimal):
                raise TypeError(f"{name} deve ser Decimal, recebido {type(value).__name__}")
        if self.costs < ZERO or self.irrf < ZERO:
            raise ValueError("custos e irrf não podem ser negativos")
        year, month = expiry_month(self.ticker)
        if (self.date.year, self.date.month) > (year, month):
            raise ValueError(f"{self.ticker} venceu em {month:02d}/{year}, antes de {self.date}")
        if self.kind is FutureEntryKind.ADJUSTMENT and self.irrf != ZERO:
            # IN RFB 1.585/2015, art. 63, I.
            raise ValueError(
                "futuro_ajuste não usa a coluna irrf: a retenção só ocorre no encerramento da "
                "posição; informe-a na linha do encerramento"
            )
