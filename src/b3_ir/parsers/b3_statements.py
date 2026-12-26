"""B3 Área do Investidor statements in XLSX (FR-003, research D-R4-3).

Two exports are read:

- **Negociação**: one row per trade, with the trade date. Source of operations.
  The statement has no brokerage costs, so operations come with zero costs and a
  warning; brokerage notes, when present, replace them (see dedup.py).
- **Movimentação**: custody movements. Source of corporate events (split, reverse
  split, bonus, subscription) and income (dividends, JCP, FII income). Its "Transferência -
  Liquidação" rows repeat the trades with the settlement date, so they never become
  operations; they only tell which trades should exist in the other files.

The type of statement is detected from the header row. Column names are matched
accent- and case-insensitively against known aliases (labels as listed in MonnaIA's
movement catalog, research/r6-prior-art.md).
"""

from __future__ import annotations

import re
import unicodedata
import warnings
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from b3_ir.domain.classify import ASSET_OF_RIGHT
from b3_ir.domain.future_entries import is_future
from b3_ir.domain.models import CorporateEvent, EventKind, IncomeEntry, IncomeKind, Operation, Side
from b3_ir.errors import ParseError
from b3_ir.money import ZERO, brl_text, parse_number, to_decimal, within_limit
from b3_ir.parsers.future_rows import FutureTrade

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
_TRANSFER = "transferencia"
_EXERCISED = "direitos de subscricao - exercido"
# Steps of a subscription that neither buy nor sell (specs/007-movement-statement).
_SUBSCRIPTION_STEPS = (
    "direito de subscricao",
    "direito sobras de subscricao",
    "direito sobras de subscricao - nao exercido",
    "direitos de subscricao - nao exercido",
    "solicitacao de subscricao",
    "cancelamento de subscricao",
    "recibo de subscricao",
)
_TRANSFER_OF_RIGHTS = "cessao de direitos"
_REQUESTED_TRANSFER = "cessao de direitos - solicitada"
_FRACTION = "fracao em ativos"
_FRACTION_AUCTION = "leilao de fracao"
_LOAN = "emprestimo"
# What the borrower pays back when the company distributes something during the loan. The
# label may carry the kind: "Reembolso - Juros Sobre Capital Próprio".
_REFUND = "reembolso"
# Days between the lending contract and the shares leaving or coming back.
_LENDING_WINDOW = timedelta(days=5)
_FIXED_INCOME = re.compile(r"(cdb|rdb|lc|lci|lca|lcd|lf|lig|cri|cra|deb) - |tesouro ")
# Codes of rights and receipts, and the asset that each right gives.
_RIGHT_OR_RECEIPT = re.compile(r"[A-Z0-9]{4}(1|2|9|10|12|13|14|15)")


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


@dataclass(frozen=True)
class RightTransfer:
    """Subscription right that changed hands ("Cessão de Direitos"), without a sure price."""

    date: date
    ticker: str
    side: Side
    source: str


@dataclass(frozen=True)
class FractionSale:
    """Fraction of a share sold by the company in an auction, after a bonus or a split."""

    date: date
    ticker: str
    quantity: Decimal
    value: Decimal
    source: str


@dataclass
class StatementParseResult:
    operations: list[Operation] = field(default_factory=list)
    settlements: list[Settlement] = field(default_factory=list)
    right_transfers: list[RightTransfer] = field(default_factory=list)
    fraction_sales: list[FractionSale] = field(default_factory=list)
    future_trades: list[FutureTrade] = field(default_factory=list)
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
        with warnings.catch_warnings():
            # The spreadsheets of B3 have no default style, and openpyxl complains on screen.
            warnings.simplefilter("ignore", UserWarning)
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
                code = str(_cell(row, cols, "ticker") or "").strip().upper()
                if is_future(code):
                    day = _date(_cell(row, cols, "data"))
                    result.future_trades.append(FutureTrade(day, code))
                    continue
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


@dataclass(frozen=True)
class _Movement:
    """One row of Movimentação, read before knowing what the others say."""

    label: str
    kind: str
    day: date
    ticker: str
    debit: bool
    row: list[object]


def _parse_movements(
    path: Path, rows: list[tuple[int, list[object]]], cols: dict[str, int]
) -> StatementParseResult:
    result = StatementParseResult()
    movements: list[_Movement] = []
    fixed_income = 0
    for line, row in rows:
        if not any(cell not in (None, "") for cell in row):
            continue
        product = _cell(row, cols, "produto")
        if _FIXED_INCOME.match(_key(product)):
            fixed_income += 1
            continue
        try:
            movements.append(
                _Movement(
                    label=f"{path.name}#linha{line}",
                    kind=_key(_cell(row, cols, "movimentacao")),
                    day=_date(_cell(row, cols, "data")),
                    ticker=_ticker(product),
                    debit=_key(_cell(row, cols, "direcao")).startswith(("debito", "saida")),
                    row=row,
                )
            )
        except ValueError as exc:
            raise ParseError(path.name, f"linha {line}: {exc}") from exc
    if fixed_income:
        result.warnings.append(
            f"{path.name}: {fixed_income} linha(s) de renda fixa ou Tesouro Direto ficaram fora: "
            "elas são isentas ou têm o imposto retido na fonte, e não entram nesta apuração"
        )

    reversals: list[IncomeEntry] = []
    exercises: list[_Movement] = []
    transfers: list[_Movement] = []
    right_transfers: list[_Movement] = []
    requested: list[_Movement] = []
    fractions: set[str] = set()
    updated: set[str] = set()
    loans = [item for item in movements if item.kind == _LOAN]
    returned = _returned_shares(movements, loans, cols)
    steps: set[str] = set()
    for item in movements:
        try:
            if item.kind in _SETTLEMENT_LABELS:
                if item.label not in returned and not _is_lending_leg(item, loans, cols):
                    side = Side.SELL if item.debit else Side.BUY
                    result.settlements.append(
                        Settlement(item.day, item.ticker.removesuffix("F"), side)
                    )
            elif item.kind in _SUBSCRIPTION_STEPS or (
                item.kind == _CUSTODY_UPDATE and _RIGHT_OR_RECEIPT.fullmatch(item.ticker)
            ):
                steps.add(item.ticker)
            elif item.kind == _CUSTODY_UPDATE:
                updated.add(item.ticker)
            elif item.kind == _EXERCISED:
                exercises.append(item)
            elif item.kind == _TRANSFER:
                transfers.append(item)
            elif item.kind == _TRANSFER_OF_RIGHTS:
                right_transfers.append(item)
            elif item.kind == _REQUESTED_TRANSFER:
                requested.append(item)
            elif item.kind == _FRACTION:
                fractions.add(item.ticker)
            elif item.kind == _FRACTION_AUCTION and not item.debit:
                result.fraction_sales.append(
                    FractionSale(
                        item.day,
                        item.ticker.removesuffix("F"),
                        _required(_cell(item.row, cols, "quantidade"), "quantidade"),
                        _required(_cell(item.row, cols, "valor"), "valor"),
                        item.label,
                    )
                )
            elif item.kind in _EVENT_LABELS:
                _event(
                    result,
                    item.label,
                    item.day,
                    item.ticker,
                    item.kind,
                    item.debit,
                    item.row,
                    cols,
                )
            elif item.kind == _LOAN:
                _loan(result, item, cols)
            elif item.kind.startswith(_REFUND) and not _number(_cell(item.row, cols, "valor")):
                result.warnings.append(
                    f"{item.label}: 'Reembolso' de {item.ticker} sem valor não foi somado"
                )
            elif item.kind in _INCOME_LABELS or item.kind.startswith(_REFUND):
                gross = _required(_cell(item.row, cols, "valor"), "valor")
                kind = _INCOME_LABELS.get(item.kind, IncomeKind.LENDING_REFUND)
                entry = IncomeEntry(item.day, item.ticker, kind, gross, ZERO, item.label)
                (reversals if item.debit else result.income).append(entry)
            else:
                result.unsupported.append(f"{item.label}: movimentação '{item.kind}' não suportada")
        except (ValueError, ArithmeticError, TypeError) as exc:
            line_number = item.label.rpartition("#linha")[2]
            raise ParseError(path.name, f"linha {line_number}: {exc}") from exc
    for reversal in reversals:
        _reverse_income(result, reversal)
    for item in _once_per_pair(exercises, cols):
        _subscription(result, item, cols)
    _transfers(result, transfers, cols)
    _right_transfers(result, path.name, right_transfers, requested, cols)
    if updated:
        result.warnings.append(
            f"{path.name}: 'Atualização' de {', '.join(sorted(updated))} não entra no cálculo; se "
            "houve troca de ticker ou outro evento, informe-o no CSV"
        )
    if waiting := fractions - {sale.ticker for sale in result.fraction_sales}:
        result.warnings.append(
            f"{path.name}: fração de {', '.join(sorted(waiting))} retirada para leilão; a venda "
            "aparece depois, como 'Leilão de Fração'"
        )
    if steps:
        result.warnings.append(
            f"{path.name}: direitos e recibos de subscrição ({', '.join(sorted(steps))}) não "
            "mudam o cálculo; contam só o direito exercido, pelo preço pago, e o vendido"
        )
    if loans:
        names = ", ".join(sorted({item.ticker for item in loans}))
        result.warnings.append(
            f"{path.name}: aluguel de ações ({names}): a saída e a volta das ações não mudam a "
            "carteira. A remuneração tem o imposto retido na fonte e não entra no DARF"
        )
    return result


def _loan(result: StatementParseResult, item: _Movement, cols: dict[str, int]) -> None:
    """A loan row without a value only registers the contract; with one, it pays the fee.

    A unit price means that the value may be that of the shares, and a debit is what a
    borrower pays: neither is income of the lender.
    """
    value = _number(_cell(item.row, cols, "valor"))
    if not value:
        return
    if item.debit or _number(_cell(item.row, cols, "preco")):
        result.warnings.append(
            f"{item.label}: 'Empréstimo' de {item.ticker} com valor de R$ {brl_text(value)} não "
            "foi somado como remuneração: pode ser o valor das ações ou o custo de quem tomou "
            "emprestado; confira no informe de rendimentos"
        )
        return
    result.income.append(
        IncomeEntry(item.day, item.ticker, IncomeKind.LENDING_FEE, value, ZERO, item.label)
    )


def _returned_shares(
    movements: list[_Movement], loans: list[_Movement], cols: dict[str, int]
) -> set[str]:
    """Credits with a price that bring lent shares back, which look like a purchase.

    Each loan row explains one credit: same asset, same quantity, a few days later.
    """
    unused = list(loans)
    returned = set()
    for item in movements:
        if item.kind not in _SETTLEMENT_LABELS or item.debit:
            continue
        for loan in unused:
            if (
                loan.ticker == item.ticker
                and _quantity(loan, cols) == _quantity(item, cols)
                and timedelta(0) <= item.day - loan.day <= _LENDING_WINDOW
            ):
                unused.remove(loan)
                returned.add(item.label)
                break
    return returned


def _is_lending_leg(item: _Movement, lending: list[_Movement], cols: dict[str, int]) -> bool:
    """Shares leaving or coming back in a loan use the label of a trade, without a price."""
    if _number(_cell(item.row, cols, "preco")) or _number(_cell(item.row, cols, "valor")):
        return False
    return any(
        loan.ticker == item.ticker and abs(loan.day - item.day) <= _LENDING_WINDOW
        for loan in lending
    )


def _quantity(item: _Movement, cols: dict[str, int]) -> Decimal | None:
    return _number(_cell(item.row, cols, "quantidade"))


def _once_per_pair(items: list[_Movement], cols: dict[str, int]) -> list[_Movement]:
    """A credit and a debit of the same exercise count once."""
    credited = Counter((i.day, i.ticker, _quantity(i, cols)) for i in items if not i.debit)
    kept = []
    for item in items:
        key = (item.day, item.ticker, _quantity(item, cols))
        if item.debit and credited[key] > 0:
            credited[key] -= 1
            continue
        kept.append(item)
    return kept


def _subscription(result: StatementParseResult, item: _Movement, cols: dict[str, int]) -> None:
    ending = item.ticker[4:]
    if not _RIGHT_OR_RECEIPT.fullmatch(item.ticker) or ending not in ASSET_OF_RIGHT:
        result.unsupported.append(
            f"{item.label}: subscrição exercida de {item.ticker}: não sei qual ativo o direito "
            "dá; informe-a no CSV (tipo subscricao, com o preço pago em preco)"
        )
        return
    asset = item.ticker[:4] + ASSET_OF_RIGHT[ending]
    quantity = _quantity(item, cols)
    price = _number(_cell(item.row, cols, "preco"))
    total = _number(_cell(item.row, cols, "valor"))
    if quantity and not price and total:
        price = total / quantity
    if not quantity or not price:
        result.unsupported.append(
            f"{item.label}: subscrição de {asset} sem o preço pago no extrato; informe-a no CSV "
            "(tipo subscricao, com o preço pago em preco)"
        )
        return
    if total and abs(quantity * price - total) > quantity * HALF_CENT + CENT:
        result.unsupported.append(
            f"{item.label}: subscrição de {asset}: quantidade vezes preço dá "
            f"R$ {brl_text(quantity * price)}, mas o extrato diz R$ {brl_text(total)}; informe-a "
            "no CSV (tipo subscricao)"
        )
        return
    result.events.append(
        CorporateEvent(item.day, asset, EventKind.SUBSCRIPTION, quantity, price, item.label)
    )
    result.warnings.append(
        f"{item.label}: subscrição de {asset} somada à carteira em {item.day:%d/%m/%Y}, com o "
        "preço pago; se você vendeu antes de receber o ativo, confira o "
        "preço médio"
    )


def _transfers(result: StatementParseResult, items: list[_Movement], cols: dict[str, int]) -> None:
    """Shares that left one broker and entered another on the same day are still the same."""
    balance: Counter[tuple[date, str, Decimal | None]] = Counter()
    for item in items:
        balance[(item.day, item.ticker, _quantity(item, cols))] += -1 if item.debit else 1
    for item in items:
        key = (item.day, item.ticker, _quantity(item, cols))
        if balance[key] == 0 or (balance[key] < 0) != item.debit:
            continue
        balance[key] += 1 if item.debit else -1
        way = "saiu" if item.debit else "entrou"
        result.unsupported.append(
            f"{item.label}: transferência de {item.ticker} que só {way}. Se foi entre corretoras "
            "suas, nada muda; se não, informe a compra ou o saldo_inicial no CSV"
        )


def _right_transfers(
    result: StatementParseResult,
    name: str,
    items: list[_Movement],
    requested: list[_Movement],
    cols: dict[str, int],
) -> None:
    """Rights that changed hands; a request and its credit on one day are not a purchase."""
    pending = Counter((i.day, i.ticker, _quantity(i, cols)) for i in requested if i.debit)
    returned: set[str] = set()
    for item in items:
        key = (item.day, item.ticker, _quantity(item, cols))
        if not item.debit and pending[key] > 0:
            pending[key] -= 1
            returned.add(item.ticker)
            continue
        side = Side.SELL if item.debit else Side.BUY
        result.right_transfers.append(
            RightTransfer(item.day, item.ticker.removesuffix("F"), side, item.label)
        )
    if returned:
        result.warnings.append(
            f"{name}: cessão de direitos de subscrição ({', '.join(sorted(returned))}) com saída e "
            "entrada no mesmo dia: não conta como compra nem como venda. Se você recebeu dinheiro "
            "por ela, declare a venda: na bolsa, lance-a no CSV; fora da bolsa, é ganho de "
            "capital, que o b3-ir não calcula"
        )
    if alone := {ticker for (_, ticker, _), count in pending.items() if count > 0}:
        result.warnings.append(
            f"{name}: cessão de direitos de subscrição solicitada ({', '.join(sorted(alone))}): "
            "se foi venda, lance-a no CSV"
        )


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
    unit_cost: Decimal | None = None
    if kind is EventKind.BONUS:
        unit_cost = _number(_cell(row, cols, "preco"))
        if not unit_cost:
            # The cost per bonus share is set by the company (IN 1.585, art. 58, § 1º)
            # and is not always in the statement; refusing beats assuming zero.
            result.unsupported.append(
                f"{label}: bonificação de {ticker} sem custo atribuído; "
                "informe-o no CSV manual (tipo bonificacao, coluna preco)"
            )
            return
    result.events.append(CorporateEvent(day, ticker, kind, delta, unit_cost, label))
