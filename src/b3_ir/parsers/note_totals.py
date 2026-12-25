"""Check what was read from a brokerage note against the totals printed on it.

Two equalities hold on every SINACOR note:

1. sales - purchases = "Valor líquido das operações";
2. that value - fees - IRRF, when withheld = "Líquido para <date>".

A quantity, price, side or fee read wrong breaks one of them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations

from b3_ir.money import ZERO, brl_text

HALF_CENT = Decimal("0.005")
CENT = Decimal("0.01")

_AMOUNT = r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2})(?!\d)"
_SIGNED = _AMOUNT + r"(?:\s*([DC])\b)?"
_TRADES = re.compile(r"Valor l[ií]quido das opera[cç][oõ]es\s*:?\s*" + _SIGNED, re.IGNORECASE)
_NET = re.compile(r"L[ií]quido para\s*:?\s*(?:\d{2}/\d{2}/\d{4}\s*)?" + _SIGNED, re.IGNORECASE)
# Labels correpy does not read. They only count when the totals prove them right.
_EXTRA_FEES = re.compile(r"\b(?:Corretagem|ISS(?:\s*\([^)]*\))?)\s*:?\s*" + _AMOUNT, re.IGNORECASE)
_DAY_TRADE_IRRF = re.compile(
    r"I\.?R\.?R\.?F\.?\s*Day\s*Trade.*?Proje[cç][aã]o\s*:?\s*" + _AMOUNT, re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class TotalsCheck:
    fees: Decimal
    irrf: Decimal
    problem: str | None = None  # the note must be refused
    warnings: tuple[str, ...] = ()


def _amount(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


def _last(pattern: re.Pattern[str], text: str) -> tuple[Decimal, str | None] | None:
    """Last match: a note of several pages prints its totals on the last one."""
    found = list(pattern.finditer(text))
    return (_amount(found[-1][1]), found[-1][2]) if found else None


def _signed(value: Decimal, mark: str | None) -> Decimal:
    return -value if mark and mark.upper() == "D" else value


def _differs(read: Decimal, printed: tuple[Decimal, str | None], tolerance: Decimal) -> bool:
    value, mark = printed
    if mark is None:  # no D/C on the note: only the size can be compared
        return abs(abs(read) - value) > tolerance
    return abs(read - _signed(value, mark)) > tolerance


def _candidates(text: str, fees: Decimal, irrf: Decimal) -> Iterator[tuple[Decimal, Decimal, bool]]:
    """(fees, IRRF, IRRF in the net value) to try, the plain reading first."""
    extras = [_amount(m[1]) for m in _EXTRA_FEES.finditer(text)]
    day_trade = [_amount(m[1]) for m in _DAY_TRADE_IRRF.finditer(text)]
    # The day-trade tax comes first: a net value that includes it must not be missed.
    for day_irrf in dict.fromkeys([sum(day_trade, ZERO), ZERO]):
        for count in range(len(extras) + 1):
            for chosen in combinations(extras, count):
                total = fees + sum(chosen, ZERO)
                yield total, irrf + day_irrf, True
                if irrf or day_irrf:
                    yield total, irrf + day_irrf, False


def check_totals(
    text: str, trades: Decimal, count: int, fees: Decimal, irrf: Decimal
) -> TotalsCheck:
    """Compare ``trades`` (sales - purchases of ``count`` trades), fees and IRRF with ``text``."""
    printed_trades, printed_net = _last(_TRADES, text), _last(_NET, text)
    if printed_trades and _differs(trades, printed_trades, HALF_CENT * (count + 1)):
        return TotalsCheck(
            fees,
            irrf,
            f"os negócios lidos somam R$ {brl_text(abs(trades))}, mas a nota diz "
            f"R$ {brl_text(printed_trades[0])} em 'Valor líquido das operações'",
        )
    if not printed_net:
        return TotalsCheck(
            fees,
            irrf,
            warnings=(
                "não achei o valor 'Líquido para' da nota, então custos e IRRF não foram "
                "conferidos; compare-os com o PDF",
            ),
        )
    tolerance = CENT + (ZERO if printed_trades else HALF_CENT * count)
    for total, withheld, in_net in _candidates(text, fees, irrf):
        if _differs(trades - total - (withheld if in_net else ZERO), printed_net, tolerance):
            continue
        return TotalsCheck(total, withheld)
    return TotalsCheck(
        fees,
        irrf,
        f"negócios, custos (R$ {brl_text(fees)}) e IRRF (R$ {brl_text(irrf)}) lidos não chegam ao "
        f"valor 'Líquido para' da nota (R$ {brl_text(printed_net[0])})",
    )
