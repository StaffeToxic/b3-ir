"""Exact money helpers. Floats are rejected on purpose (Constitution II)."""

from __future__ import annotations

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
CENT = Decimal("0.01")

ROUNDING_MODES = {
    "half_up": ROUND_HALF_UP,
    "down": ROUND_DOWN,
}


def to_decimal(value: Decimal | int | str) -> Decimal:
    """Convert an exact input to Decimal.

    Accepts ``Decimal``, ``int`` and ``str`` (dot as decimal separator). ``float`` and
    ``bool`` are refused because they cannot represent money exactly.
    """
    if isinstance(value, bool | float):
        raise TypeError(f"valor monetário deve ser exato, recebido {type(value).__name__}")
    result = value if isinstance(value, Decimal) else Decimal(value)
    if not result.is_finite():
        raise ValueError(f"valor monetário inválido: {value!r}")
    return result


_BRL = re.compile(r"[+-]?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?")
_THOUSANDS = re.compile(r"[+-]?[1-9]\d{0,2}(\.\d{3})+")


def _clean(text: str) -> str:
    cleaned = "".join(text.replace("R$", "").split())
    if not cleaned:
        raise ValueError("número vazio")
    return cleaned


def parse_brl(text: str) -> Decimal:
    """Parse a Brazilian-formatted number such as ``"1.234,56"`` or ``"-0,01"``."""
    cleaned = _clean(text)
    if not _BRL.fullmatch(cleaned):
        raise ValueError(f"número inválido: {text.strip()!r}; escreva 1234,56 ou 1.234,56")
    return to_decimal(cleaned.replace(".", "").replace(",", "."))


def parse_number(text: str) -> Decimal:
    """Parse a number typed with a decimal comma ("1.234,56") or a decimal point ("1234.56").

    "1.000" is refused: it is a thousand in Brazil and one to a computer, and picking
    either silently could change the tax a thousandfold.
    """
    cleaned = _clean(text)
    if "," in cleaned:
        return parse_brl(cleaned)
    if _THOUSANDS.fullmatch(cleaned):
        whole, _, last = cleaned.rpartition(".")
        thousands = cleaned.replace(".", "")
        hint = f"{thousands} ou {thousands},00"
        if "." not in whole:
            hint += f" (ou {whole},{last}, se for decimal)"
        raise ValueError(f"número ambíguo: {text.strip()!r}; escreva {hint}")
    return to_decimal(cleaned)


def brl_text(value: Decimal) -> str:
    """Amount for Portuguese messages: two decimals with a decimal comma ("1,07")."""
    return f"{quantize_cents(value, 'half_up'):f}".replace(".", ",")


def quantize_cents(value: Decimal, rounding: str) -> Decimal:
    """Round to cents with an explicit mode; callers pass the mode cited in rules.py."""
    try:
        mode = ROUNDING_MODES[rounding]
    except KeyError:
        raise ValueError(f"modo de arredondamento desconhecido: {rounding}") from None
    return value.quantize(CENT, rounding=mode)
