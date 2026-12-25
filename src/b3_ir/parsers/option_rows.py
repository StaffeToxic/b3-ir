"""CSV rows of option events: ``vencimento`` and ``exercicio`` (specs/003-expansion/spec.md)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from b3_ir.domain.models import OptionEvent, OptionEventKind
from b3_ir.domain.option_codes import is_option
from b3_ir.money import ZERO, parse_number


def _number(row: dict[str, str], column: str) -> Decimal:
    raw = row.get(column, "")
    if not raw:
        raise ValueError(f"{column}: valor obrigatório vazio")
    try:
        return parse_number(raw)
    except (InvalidOperation, ValueError) as exc:
        detail = str(exc) if "ambíguo" in str(exc) else f"número inválido: {raw!r}"
        raise ValueError(f"{column}: {detail}") from None


def _refuse_amount(row: dict[str, str], column: str, reason: str) -> None:
    # Dropping an amount the user typed would change the tax without notice.
    if row.get(column) and _number(row, column) != ZERO:
        raise ValueError(f"{column} deve ficar vazio: {reason}")


def parse_option_row(row: dict[str, str], day: date, source: str) -> OptionEvent:
    """Parse one row whose values are stripped and whose keys are lowercase."""
    try:
        kind = OptionEventKind(row["tipo"].lower().replace("í", "i"))
    except ValueError:
        raise ValueError(f"tipo desconhecido: {row['tipo']!r}") from None
    ticker = row["ticker"].upper()
    if not is_option(ticker):
        raise ValueError(f"{kind} exige um código de opção, recebido {ticker!r}")
    quantity = _number(row, "quantidade")
    _refuse_amount(row, "irrf", f"não há retenção em {kind}")

    strike: Decimal | None = None
    costs = ZERO
    underlying: str | None = None
    if kind is OptionEventKind.EXERCISE:
        strike = _number(row, "preco")
        costs = _number(row, "custos") if row.get("custos") else ZERO
        underlying = row.get("novo_ticker", "").upper()
        if not underlying:
            raise ValueError("exercicio exige o ativo objeto na coluna novo_ticker")
    else:
        _refuse_amount(row, "custos", "o vencimento não tem custos")
        _refuse_amount(row, "preco", "o vencimento usa o prêmio já registrado")
    return OptionEvent(day, ticker, kind, quantity, strike, underlying, source, costs)
