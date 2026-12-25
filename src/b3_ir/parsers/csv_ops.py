"""Manual CSV of operations and corporate events (FR-015, contracts/cli.md)."""

from __future__ import annotations

import csv
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from b3_ir.domain.models import (
    CapitalReturn,
    CorporateEvent,
    DarfPayment,
    EventKind,
    LedgerEvent,
    LossBucket,
    OpeningPosition,
    Operation,
    PriorLoss,
    Side,
    TickerChange,
)
from b3_ir.errors import ParseError
from b3_ir.money import ZERO, parse_number
from b3_ir.parsers.option_rows import parse_option_row

REQUIRED_COLUMNS = ("data", "tipo", "ticker", "quantidade")
SETTLEMENT_DAYS = 2

_SIDES = {"compra": Side.BUY, "venda": Side.SELL}
_EVENTS = {
    "desdobramento": EventKind.SPLIT,
    "grupamento": EventKind.REVERSE_SPLIT,
    "bonificacao": EventKind.BONUS,
}


@dataclass
class CsvParseResult:
    operations: list[Operation] = field(default_factory=list)
    events: list[LedgerEvent] = field(default_factory=list)
    prior_losses: list[PriorLoss] = field(default_factory=list)
    payments: list[DarfPayment] = field(default_factory=list)


def _number(text: str | None, default: Decimal | None = None) -> Decimal:
    raw = (text or "").strip()
    if not raw:
        if default is None:
            raise ValueError("valor obrigatório vazio")
        return default
    return parse_number(raw)


def _date(text: str) -> date:
    raw = text.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()  # noqa: DTZ007 - dates only
        except ValueError:
            continue
    raise ValueError(f"data inválida: {raw!r}")


def _plain(text: str) -> str:
    """Lower case without accents, so "Bonificação" and "bonificacao" are the same."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _read_text(path: Path) -> str:
    # Excel in Brazil saves "CSV" as Windows-1252 and "CSV UTF-8" with a BOM.
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ParseError(path.name, "codificação não reconhecida; salve o arquivo como CSV UTF-8")


def parse_operations_csv(path: Path) -> CsvParseResult:
    lines = _read_text(path).splitlines()
    delimiter = ";" if lines and ";" in lines[0] else ","
    reader = csv.DictReader(lines, delimiter=delimiter)
    columns = {(name or "").strip().lower() for name in reader.fieldnames or []}
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise ParseError(path.name, f"colunas ausentes: {', '.join(missing)}")

    result = CsvParseResult()
    for line_no, raw_row in enumerate(reader, start=2):
        # DictReader puts cells beyond the header under None, as a list.
        extra = raw_row.pop(None, None)
        if extra and any(cell.strip() for cell in extra):
            raise ParseError(path.name, f"linha {line_no}: mais valores que colunas no cabeçalho")
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        if not any(row.values()):
            continue
        source = f"{path.name}#linha{line_no}"
        try:
            _parse_row(row, source, result)
        except (ValueError, InvalidOperation, TypeError) as exc:
            raise ParseError(path.name, f"linha {line_no}: {exc}") from exc
    return result


def _require_empty(row: dict[str, str], *columns: str) -> None:
    """Refuse a value the row type does not use, instead of ignoring it silently."""
    for column in columns:
        if _number(row.get(column), ZERO) != ZERO:
            raise ValueError(f"{row['tipo']} não usa a coluna {column}; deixe-a vazia")


def _loss_bucket(text: str) -> LossBucket:
    if text.lower() == "fiagro":
        return LossBucket.FII  # one balance for both kinds of fund
    try:
        return LossBucket(text.lower())
    except ValueError:
        names = ", ".join(bucket.value.upper() for bucket in LossBucket)
        raise ValueError(f"tipo de prejuízo inválido: {text!r}; use {names}") from None


def _parse_ledger_row(
    kind: str, day: date, ticker: str, row: dict[str, str], source: str, result: CsvParseResult
) -> bool:
    """Parse the rows of specs/003-expansion that are not trades; False if not one of them."""
    match kind:
        case "saldo_inicial":
            _require_empty(row, "custos", "irrf")
            quantity, price = _number(row["quantidade"]), _number(row.get("preco"))
            result.events.append(OpeningPosition(day, ticker, quantity, price, source))
        case "prejuizo_anterior":
            _require_empty(row, "quantidade", "custos", "irrf")
            amount = _number(row.get("preco"))
            result.prior_losses.append(PriorLoss(day, _loss_bucket(ticker), amount, source))
        case "troca_ticker":
            _require_empty(row, "preco", "custos", "irrf")
            new_ticker = row.get("novo_ticker", "").upper()
            quantity = _number(row["quantidade"])
            result.events.append(TickerChange(day, ticker, new_ticker, quantity, source))
        case "restituicao_capital":
            _require_empty(row, "quantidade", "custos", "irrf")
            amount = _number(row.get("preco"))
            result.events.append(CapitalReturn(day, ticker, amount, source))
        case "darf_pago":
            _require_empty(row, "quantidade", "irrf")
            principal, additions = _number(row.get("preco")), _number(row.get("custos"), ZERO)
            result.payments.append(DarfPayment(day, ticker, principal, additions, source))
        case "vencimento" | "exercicio":
            result.events.append(parse_option_row({**row, "tipo": kind}, day, source))
        case _:
            return False
    return True


def _parse_row(row: dict[str, str], source: str, result: CsvParseResult) -> None:
    kind = _plain(row["tipo"])
    day = _date(row["data"])
    ticker = row["ticker"].upper()
    if _parse_ledger_row(kind, day, ticker, row, source, result):
        return
    quantity = _number(row["quantidade"])
    if kind in _SIDES:
        result.operations.append(
            Operation(
                trade_date=day,
                settlement_date=day + timedelta(days=SETTLEMENT_DAYS),
                ticker=ticker,
                side=_SIDES[kind],
                quantity=quantity,
                unit_price=_number(row.get("preco")),
                costs=_number(row.get("custos"), ZERO),
                irrf=_number(row.get("irrf"), ZERO),
                source=source,
                broker=row.get("corretora") or None,
            )
        )
    elif kind in _EVENTS:
        event_kind = _EVENTS[kind]
        delta = -quantity if event_kind is EventKind.REVERSE_SPLIT else quantity
        bonus_cost = _number(row.get("preco")) if event_kind is EventKind.BONUS else None
        result.events.append(CorporateEvent(day, ticker, event_kind, delta, bonus_cost, source))
    else:
        raise ValueError(f"tipo desconhecido: {row['tipo']!r}")
