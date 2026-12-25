"""B3 Área do Investidor statements in XLSX (FR-003, research D-R4-3).

Two exports are read:

- **Negociação**: one row per trade, with the trade date. Source of operations.
  The statement has no brokerage costs, so operations come with zero costs and a
  warning; brokerage notes, when present, replace them (see dedup.py).
- **Movimentação**: custody movements. Source of corporate events (split, reverse
  split, bonus) and income (dividends, JCP, FII income). Its "Transferência -
  Liquidação" rows repeat the trades with the settlement date, so they never become
  operations; they only tell which trades should exist in the other files.

The type of statement is detected from the header row. Column names are matched
accent- and case-insensitively against known aliases (labels as listed in MonnaIA's
movement catalog, research/r6-prior-art.md).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from b3_ir.domain.models import CorporateEvent, EventKind, IncomeEntry, IncomeKind, Operation, Side
from b3_ir.errors import ParseError
from b3_ir.money import ZERO, brl_text, parse_number, to_decimal, within_limit

SETTLEMENT_DAYS = 2
CENT = Decimal("0.01")
HALF_CENT = Decimal("0.005")

TRADE_COLUMNS = {
    "data": ("data do negocio", "data negocio", "data"),
    "tipo": ("tipo de movimentacao", "tipo de operacao", "compra/venda", "tipo"),
    "mercado": ("mercado",),
    "instituicao": ("instituicao", "corretora"),
    "ticker": ("codigo de negociacao", "codigo", "ticker", "ativo"),
    "quantidade": ("quantidade", "qtd", "quant"),
    "preco": ("preco", "preco unitario"),
    "valor": ("valor", "valor total", "valor da operacao"),
}
MOVEMENT_COLUMNS = {
    "direcao": ("entrada/saida", "entrada / saida", "credito/debito"),
    "data": ("data", "data da movimentacao"),
    "movimentacao": ("movimentacao", "tipo de movimentacao"),
    "produto": ("produto", "ativo"),
    "instituicao": ("instituicao", "corretora"),
    "quantidade": ("quantidade", "qtd"),
    "preco": ("preco unitario", "preco"),
    "valor": ("valor da operacao", "valor"),
}

_SPOT_MARKETS = ("mercado a vista", "mercado fracionario", "a vista", "vista", "")
# Exercises have a market of their own and are left out: they need the premium.
_OPTION_MARKETS = ("opcao de compra", "opcao de venda")
_EVENT_LABELS = {
    "desdobro": EventKind.SPLIT,
    "desdobramento": EventKind.SPLIT,
    "grupamento": EventKind.REVERSE_SPLIT,
    "agrupamento": EventKind.REVERSE_SPLIT,
    "bonificacao em ativos": EventKind.BONUS,
    "bonificacao": EventKind.BONUS,
}
_INCOME_LABELS = {
    "dividendo": IncomeKind.DIVIDEND,
    "juros sobre capital proprio": IncomeKind.JCP,
    "rendimento": IncomeKind.FII_INCOME,
}
_SETTLEMENT_LABELS = ("transferencia - liquidacao", "compra / venda", "compra/venda")
_CUSTODY_UPDATE = "atualizacao"


def _key(text: object) -> str:
    """Lowercase, accent-free, single-spaced, without the ' - transferido' suffix."""
    raw = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    cleaned = " ".join(raw.lower().replace(".", "").split())
    return cleaned.removesuffix(" - transferido")


@dataclass(frozen=True)
class Settlement:
    """Trade seen only through its settlement: date, ticker and side, without a price."""

    date: date
    ticker: str
    side: Side


@dataclass
class StatementParseResult:
    operations: list[Operation] = field(default_factory=list)
    settlements: list[Settlement] = field(default_factory=list)
    events: list[CorporateEvent] = field(default_factory=list)
    income: list[IncomeEntry] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _find_columns(header: Sequence[object], aliases: dict[str, tuple[str, ...]]) -> dict[str, int]:
    keys = [_key(cell) for cell in header]
    found: dict[str, int] = {}
    for name, options in aliases.items():
        for option in options:
            if option in keys:
                found[name] = keys.index(option)
                break
    return found


def _date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()  # noqa: DTZ007 - dates only
        except ValueError:
            continue
    raise ValueError(f"data inválida: {text!r}")


def _number(value: object) -> Decimal | None:
    """Numbers come as int, float (openpyxl) or text like 'R$ 1.234,56'; '-' means empty."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return within_limit(Decimal(value))
    if isinstance(value, float):
        # Spreadsheet cells hold binary floats; go through repr to keep the typed digits.
        return within_limit(to_decimal(repr(value)))
    text = str(value).strip()
    if text in {"", "-"}:
        return None
    return parse_number(text)


def _required(value: object, name: str) -> Decimal:
    number = _number(value)
    if number is None:
        raise ValueError(f"{name} vazio")
    return number


def _ticker(product: object) -> str:
    """'PETR4 - PETROLEO BRASILEIRO S.A.' -> 'PETR4'."""
    return str(product or "").split(" - ")[0].strip().upper()


def _rows(path: Path) -> Iterator[tuple[int, list[object]]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - openpyxl is a runtime dependency
        raise ParseError(path.name, "openpyxl não instalado") from exc
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several types on corrupt files
        raise ParseError(path.name, f"planilha inválida: {exc}") from exc
    try:
        sheet = workbook.worksheets[0]
        # The file states its own size, and rows beyond a wrong one would be skipped.
        sheet.reset_dimensions()
        for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            yield index, list(row)
        if ignored := [other.title for other in workbook.worksheets[1:] if _has_rows(other)]:
            raise ParseError(
                path.name,
                f"há dados em mais de uma aba ({', '.join(ignored)}); salve cada aba em um arquivo",
            )
    except ParseError:
        raise
    except Exception as exc:  # a truncated sheet only fails while its rows are read
        raise ParseError(path.name, f"planilha inválida: {exc}") from exc
    finally:
        workbook.close()


def _has_rows(sheet: Any) -> bool:
    sheet.reset_dimensions()
    return any(cell not in (None, "") for row in sheet.iter_rows(values_only=True) for cell in row)


def parse_b3_statement(path: Path) -> StatementParseResult:
    rows = list(_rows(path))
    for position, (_, header) in enumerate(rows[:20]):
        trade_cols = _find_columns(header, TRADE_COLUMNS)
        if {"data", "tipo", "ticker", "quantidade", "preco"} <= trade_cols.keys():
            return _parse_trades(path, rows[position + 1 :], trade_cols)
        movement_cols = _find_columns(header, MOVEMENT_COLUMNS)
        if {"direcao", "data", "movimentacao", "produto", "quantidade"} <= movement_cols.keys():
            return _parse_movements(path, rows[position + 1 :], movement_cols)
    raise ParseError(
        path.name, "cabeçalho de extrato da B3 (Negociação ou Movimentação) não encontrado"
    )


def _cell(row: list[object], cols: dict[str, int], name: str) -> Any:
    index = cols.get(name)
    return row[index] if index is not None and index < len(row) else None


def _parse_trades(
    path: Path, rows: list[tuple[int, list[object]]], cols: dict[str, int]
) -> StatementParseResult:
    result = StatementParseResult()
    for line, row in rows:
        if not any(cell not in (None, "") for cell in row):
            continue
        label = f"{path.name}#linha{line}"
        try:
            market = _key(_cell(row, cols, "mercado"))
            if market not in _SPOT_MARKETS and not market.startswith(_OPTION_MARKETS):
                result.unsupported.append(f"{label}: mercado '{market}' fora do escopo")
                continue
            kind = _key(_cell(row, cols, "tipo"))
            side = {"compra": Side.BUY, "venda": Side.SELL}.get(kind)
            if side is None:
                raise ValueError(f"tipo de negócio desconhecido: {kind!r}")
            day = _date(_cell(row, cols, "data"))
            broker = str(_cell(row, cols, "instituicao") or "").strip() or None
            operation = Operation(
                trade_date=day,
                settlement_date=day + timedelta(days=SETTLEMENT_DAYS),
                ticker=_ticker(_cell(row, cols, "ticker")).removesuffix("F"),
                side=side,
                quantity=_required(_cell(row, cols, "quantidade"), "quantidade"),
                unit_price=_required(_cell(row, cols, "preco"), "preço"),
                costs=ZERO,
                irrf=ZERO,
                source=label,
                broker=broker,
            )
            result.operations.append(operation)
            stated = _number(_cell(row, cols, "valor"))
            # The price may be shown rounded to cents: half a cent for each share.
            tolerance = operation.quantity * HALF_CENT + CENT
            if stated and abs(operation.gross_value - stated) > tolerance:
                result.warnings.append(
                    f"{label}: {operation.ticker}: quantidade vezes preço dá "
                    f"R$ {brl_text(operation.gross_value)}, mas o extrato diz "
                    f"R$ {brl_text(stated)}; confira a linha"
                )
        except (ValueError, ArithmeticError, TypeError) as exc:
            raise ParseError(path.name, f"linha {line}: {exc}") from exc
    if result.operations:
        result.warnings.append(
            f"{path.name}: o extrato de negociação não traz custos nem IRRF; "
            "use as notas de corretagem para o custo exato"
        )
    return result


def _parse_movements(
    path: Path, rows: list[tuple[int, list[object]]], cols: dict[str, int]
) -> StatementParseResult:
    result = StatementParseResult()
    reversals: list[IncomeEntry] = []
    for line, row in rows:
        if not any(cell not in (None, "") for cell in row):
            continue
        label = f"{path.name}#linha{line}"
        movement = _key(_cell(row, cols, "movimentacao"))
        try:
            day = _date(_cell(row, cols, "data"))
            ticker = _ticker(_cell(row, cols, "produto"))
            debit = _key(_cell(row, cols, "direcao")).startswith(("debito", "saida"))
            if movement in _SETTLEMENT_LABELS:
                result.settlements.append(
                    Settlement(day, ticker.removesuffix("F"), Side.SELL if debit else Side.BUY)
                )
            elif movement == _CUSTODY_UPDATE:
                result.warnings.append(
                    f"{label}: 'Atualização' de {ticker} não entra no cálculo; se houve troca de "
                    "ticker ou outro evento, informe-o no CSV"
                )
            elif movement in _EVENT_LABELS:
                _event(result, label, day, ticker, movement, debit, row, cols)
            elif movement in _INCOME_LABELS:
                gross = _required(_cell(row, cols, "valor"), "valor")
                entry = IncomeEntry(day, ticker, _INCOME_LABELS[movement], gross, ZERO, label)
                (reversals if debit else result.income).append(entry)
            else:
                result.unsupported.append(f"{label}: movimentação '{movement}' não suportada")
        except (ValueError, ArithmeticError, TypeError) as exc:
            raise ParseError(path.name, f"linha {line}: {exc}") from exc
    for reversal in reversals:
        _reverse_income(result, reversal)
    return result


def _reverse_income(result: StatementParseResult, reversal: IncomeEntry) -> None:
    """Cancel the credit that a debit row takes back; report a debit without one."""
    for index, entry in enumerate(result.income):
        if (entry.ticker, entry.kind, entry.gross) == (
            reversal.ticker,
            reversal.kind,
            reversal.gross,
        ):
            del result.income[index]
            return
    result.unsupported.append(
        f"{reversal.source}: estorno de {reversal.kind} de {reversal.ticker} sem o crédito "
        "correspondente no mesmo extrato"
    )


def _event(
    result: StatementParseResult,
    label: str,
    day: date,
    ticker: str,
    movement: str,
    debit: bool,
    row: list[object],
    cols: dict[str, int],
) -> None:
    kind = _EVENT_LABELS[movement]
    quantity = _required(_cell(row, cols, "quantidade"), "quantidade")
    delta = -quantity if debit or kind is EventKind.REVERSE_SPLIT else quantity
    if kind is EventKind.REVERSE_SPLIT and not debit and quantity > ZERO:
        # A reverse split in the statement is a debit; a credit row is unexpected.
        result.unsupported.append(f"{label}: grupamento lançado como crédito")
        return
    if kind is EventKind.SPLIT and debit:
        result.unsupported.append(f"{label}: desdobro lançado como débito")
        return
    bonus_cost: Decimal | None = None
    if kind is EventKind.BONUS:
        bonus_cost = _number(_cell(row, cols, "preco"))
        if not bonus_cost:
            # The cost per bonus share is set by the company (IN 1.585, art. 58, § 1º)
            # and is not always in the statement; refusing beats assuming zero.
            result.unsupported.append(
                f"{label}: bonificação de {ticker} sem custo atribuído; "
                "informe-o no CSV manual (tipo bonificacao, coluna preco)"
            )
            return
    result.events.append(CorporateEvent(day, ticker, kind, delta, bonus_cost, label))
