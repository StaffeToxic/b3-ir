"""SINACOR brokerage notes (PDF) via correpy (FR-001, research D-R4-1).

correpy depends on PyMuPDF (AGPL-3.0), so it is an optional extra
(``pip install "b3-ir[pdf]"``) imported only when a PDF is read; the rest of b3-ir
stays free of AGPL code.

What b3-ir takes from correpy is only what the note states: trades, fees and the
IRRF line. correpy's own per-trade IRRF estimate is ignored; the note's IRRF is
allocated to the sales proportionally to their value, and note fees are allocated
to all trades proportionally to their value (IN RFB 1.585/2015, art. 56, § 4º).

correpy reads what it cannot understand as zero, or not at all. So each note is checked
against the totals printed on it (note_totals.py) and refused when they disagree.
"""

from __future__ import annotations

import io
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol

from b3_ir.catalog import Catalog, load_catalog
from b3_ir.domain.classify import asset_class_of
from b3_ir.domain.costs import allocate_costs
from b3_ir.domain.models import AssetClass, Operation, Side
from b3_ir.errors import ParseError, UnsupportedOperationError
from b3_ir.money import ZERO
from b3_ir.parsers.note_totals import check_totals

SETTLEMENT_DAYS = 2
FEE_FIELDS = (
    "settlement_fee",
    "registration_fee",
    "term_fee",
    "ana_fee",
    "emoluments",
    "operational_fee",
    "execution",
    "custody_fee",
    "taxes",
    "others",
)
INSTALL_HINT = (
    'leitura de PDF requer o extra opcional: pip install "b3-ir[pdf]" (inclui PyMuPDF, AGPL-3.0)'
)


class _Security(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def ticker(self) -> str | None: ...


class _Transaction(Protocol):
    @property
    def transaction_type(self) -> Any: ...  # correpy TransactionType ("buy" / "sell")
    @property
    def amount(self) -> Decimal: ...
    @property
    def unit_price(self) -> Decimal: ...
    @property
    def security(self) -> _Security: ...


class _Note(Protocol):
    @property
    def reference_id(self) -> int: ...
    @property
    def reference_date(self) -> date: ...
    @property
    def irrf(self) -> Decimal: ...
    @property
    def transactions(self) -> Sequence[_Transaction]: ...


@dataclass
class NoteParseResult:
    operations: list[Operation] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _side(transaction: _Transaction) -> Side:
    value = str(getattr(transaction.transaction_type, "value", transaction.transaction_type))
    if value.lower() == "buy":
        return Side.BUY
    if value.lower() == "sell":
        return Side.SELL
    raise ParseError("nota", f"tipo de negócio desconhecido: {value}")


def _fees(note: _Note) -> Decimal:
    return sum((Decimal(getattr(note, name, ZERO)) for name in FEE_FIELDS), ZERO)


def _trades_value(note: _Note) -> Decimal:
    """Sales minus purchases, as in "Valor líquido das operações"."""
    return sum(
        (t.amount * t.unit_price * (1 if _side(t) is Side.SELL else -1) for t in note.transactions),
        ZERO,
    )


def _unreadable(note: _Note) -> str | None:
    if not note.transactions:
        return "nenhum negócio reconhecido"
    for transaction in note.transactions:
        if transaction.amount <= ZERO or transaction.unit_price <= ZERO:
            return f"quantidade ou preço de '{transaction.security.name}' não reconhecido"
    return None


def _allocate_irrf(operations: list[Operation], irrf: Decimal, label: str) -> list[Operation]:
    sells = [i for i, op in enumerate(operations) if op.side is Side.SELL]
    if irrf == ZERO:
        return operations
    if not sells:
        raise ParseError(label, f"IRRF de {irrf} sem vendas na nota")
    total = sum((operations[i].gross_value for i in sells), ZERO)
    result = list(operations)
    remaining = irrf
    for position, index in enumerate(sells):
        op = operations[index]
        share = remaining if position == len(sells) - 1 else irrf * op.gross_value / total
        remaining -= share
        result[index] = replace(op, irrf=share)
    return result


def notes_to_operations(
    notes: Iterable[_Note],
    source: str,
    broker: str | None = None,
    catalog: Catalog | None = None,
    printed: Mapping[int, str] | None = None,
) -> NoteParseResult:
    """Convert parsed notes into operations; out-of-scope trades are listed, not guessed.

    Notes usually print the trading name ("BBSEGURIDADE ON NM"), not the ticker; the
    bundled catalog resolves it. correpy's ticker is only a fallback for notes that
    print the ticker itself, because its regex can extract a bogus ticker from a
    trading name. An unknown or ambiguous name is refused.

    ``printed`` has the text of each note, by position, to check its totals.
    """
    catalog = catalog or load_catalog()
    result = NoteParseResult()
    for position, note in enumerate(notes):
        label = f"{source}#nota{note.reference_id}"
        day = note.reference_date
        if problem := _unreadable(note):
            hint = ""
            if not note.transactions and "ajuste" in (printed or {}).get(position, "").lower():
                # correpy 0.6 does not read the table of BM&F notes (specs/013-futures).
                hint = (
                    ". Se for uma nota de contratos futuros (BM&F), lance os ajustes no CSV, com "
                    "os tipos futuro_day_trade, futuro_ajuste e futuro_encerramento"
                )
            result.unsupported.append(f"{label}: {problem}; nota ignorada inteira{hint}")
            continue
        fees, irrf = _fees(note), Decimal(note.irrf)
        if printed is not None:
            check = check_totals(
                printed.get(position, ""), _trades_value(note), len(note.transactions), fees, irrf
            )
            if check.problem:
                result.unsupported.append(f"{label}: {check.problem}; nota ignorada inteira")
                continue
            result.warnings.extend(f"{label}: {warning}" for warning in check.warnings)
            fees, irrf = check.fees, check.irrf
        operations: list[Operation] = []
        skipped = False
        for transaction in note.transactions:
            name = transaction.security.name
            ticker = (catalog.ticker_for_name(name) or transaction.security.ticker or "").upper()
            if not ticker:
                result.unsupported.append(f"{label}: ticker não identificado em '{name}'")
                skipped = True
                continue
            try:
                asset_class, _ = asset_class_of(ticker, catalog.asset_classes, catalog.refused)
                if asset_class is AssetClass.OPTION:
                    # No real note with options was checked: an exercise could look like a
                    # plain share trade and lose the premium.
                    raise UnsupportedOperationError(
                        ticker, "opções em nota de corretagem: lance os negócios da nota no CSV"
                    )
            except UnsupportedOperationError as exc:
                result.unsupported.append(f"{label}: {exc}")
                skipped = True
                continue
            operations.append(
                Operation(
                    trade_date=day,
                    settlement_date=day + timedelta(days=SETTLEMENT_DAYS),
                    ticker=ticker,
                    side=_side(transaction),
                    quantity=Decimal(transaction.amount),
                    unit_price=Decimal(transaction.unit_price),
                    costs=ZERO,
                    irrf=ZERO,
                    source=label,
                    broker=broker,
                )
            )
        if skipped and operations:
            # Fees and IRRF cover the whole note; allocating them to a subset would
            # misstate costs, so the note is refused as a whole.
            result.unsupported.append(f"{label}: nota com itens fora do escopo ignorada inteira")
            continue
        if not operations:
            continue
        with_costs = allocate_costs(operations, fees)
        result.operations.extend(_allocate_irrf(with_costs, irrf, label))
    return result


def parse_sinacor(
    path: Path, broker: str | None = None, password: str | None = None
) -> NoteParseResult:
    try:
        # PyMuPDF prints on the standard output, in the middle of the report, that correpy uses
        # its old name.
        import_module("pymupdf").set_messages(stream=io.StringIO())
        from correpy.parsers.brokerage_notes.parser_factory import ParserFactory
    except ImportError as exc:
        raise ParseError(path.name, INSTALL_HINT) from exc
    try:
        content = io.BytesIO(path.read_bytes())
        parser = ParserFactory(brokerage_note=content, password=password).get_parser()
        notes = parser.parse_brokerage_note()
        printed, unknown_pages = _printed_text(parser, notes)
    except Exception as exc:  # correpy raises assorted errors on unsupported layouts
        if type(exc).__name__ == "InvalidPasswordException":
            raise ParseError(path.name, "o PDF pede senha; salve uma cópia sem senha") from exc
        detail = str(exc) or type(exc).__name__
        raise ParseError(path.name, f"nota não reconhecida pelo correpy: {detail}") from exc
    if not notes:
        if _is_statement(parser):
            raise ParseError(
                path.name,
                "este PDF é um extrato da Área do Investidor da B3, não uma nota; baixe o mesmo "
                "extrato em Excel e envie a planilha",
            )
        raise ParseError(
            path.name, "nenhuma nota de corretagem reconhecida; lance os negócios no CSV"
        )
    result = notes_to_operations(notes, path.name, broker, printed=printed)
    if unknown_pages:
        result.warnings.append(
            f"{path.name}: página(s) sem nota reconhecida: "
            f"{', '.join(map(str, unknown_pages))}; confira se há negócios nelas"
        )
    return result


def _is_statement(parser: Any) -> bool:
    """Movimentação or Negociação saved as PDF, which correpy takes for an empty note."""
    text = " ".join(page.get_text() for page in parser.fitz_parser.document).lower()
    return "movimentação" in text and ("entrada/saída" in text or "tipo de movimentação" in text)


def _printed_text(parser: Any, notes: Sequence[_Note]) -> tuple[dict[int, str], list[int]]:
    """Text of each note, by its position in ``notes``, and the pages of no note."""
    lines: dict[int, list[str]] = {}
    unknown_pages = []
    for page, words in zip(parser.fitz_parser.document, parser.fitz_parser.words, strict=True):
        try:
            # Finds the note correpy put this page in; every note already exists here.
            note = parser._get_or_create_brokerage_note_by_page(page.get_textpage(), page.number)
        except Exception:  # correpy skips such pages without a word
            unknown_pages.append(page.number + 1)
            continue
        position = next((i for i, known in enumerate(notes) if known is note), None)
        if position is None:
            unknown_pages.append(page.number + 1)
            continue
        grouped = parser._sort_and_group_elements_by_line_on_file(words)
        lines.setdefault(position, []).extend(
            " ".join(word.value for word in line) for line in grouped
        )
    return {position: "\n".join(text) for position, text in lines.items()}, unknown_pages
