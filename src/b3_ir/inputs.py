"""Load every supported input file into one set of operations, events and income.

Shared by the CLI and the local web interface, so both compute the same result.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path

from b3_ir.catalog import load_catalog
from b3_ir.domain.classify import asset_class_of, classify, right_of
from b3_ir.domain.future_entries import FutureEntry
from b3_ir.domain.futures import refuse_broken
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import (
    AssetClass,
    CorporateEvent,
    DarfPayment,
    EventKind,
    IncomeEntry,
    IncomeKind,
    LedgerEvent,
    OpeningPosition,
    Operation,
    OptionEvent,
    PriorBalance,
    Side,
    TickerChange,
)
from b3_ir.errors import B3IRError, ParseError, UnsupportedOperationError
from b3_ir.money import brl_text
from b3_ir.parsers.b3_statements import (
    FractionSale,
    RightTransfer,
    Settlement,
    parse_b3_statement,
)
from b3_ir.parsers.csv_ops import parse_operations_csv
from b3_ir.parsers.dedup import deduplicate, deduplicate_events, merge_files
from b3_ir.parsers.future_rows import FutureTrade, missing_futures
from b3_ir.parsers.sinacor import parse_sinacor
from b3_ir.rules import UNVERIFIED

# Days between the ex date of an event and its credit in the statement, with slack.
EX_DATE_WINDOW = timedelta(days=10)
# Days between a trade and its settlement: D+3 until 2019, plus holidays.
SETTLEMENT_WINDOW = timedelta(days=10)
# Two business days, with a weekend and the New Year holiday in between.
BALANCE_WINDOW = timedelta(days=6)


@dataclass
class Inputs:
    operations: list[Operation] = field(default_factory=list)
    events: list[LedgerEvent] = field(default_factory=list)
    prior_losses: list[PriorBalance] = field(default_factory=list)
    income: list[IncomeEntry] = field(default_factory=list)
    payments: list[DarfPayment] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def classified(self) -> list[Operation]:
        """Operations with asset class and trade type; classification warnings recorded."""
        operations, warnings = classify(self.operations, load_catalog().asset_classes)
        self.warnings.extend(w for w in warnings if w not in self.warnings)
        return operations


def input_files(entries: Sequence[str | Path]) -> list[Path]:
    files: list[Path] = []
    for entry in entries:
        path = Path(entry)
        if path.is_dir():
            files.extend(sorted(p for p in path.rglob("*") if p.is_file()))
        elif path.is_file():
            files.append(path)
        else:
            raise B3IRError(f"entrada não encontrada: {entry}")
    return files


@dataclass
class _PerFile:
    """Rows kept apart by file, because files of one kind may overlap."""

    typed: list[list[Operation]] = field(default_factory=list)
    notes: dict[tuple[object, ...], list[Operation]] = field(default_factory=dict)
    statements: list[list[Operation]] = field(default_factory=list)
    settlements: list[Settlement] = field(default_factory=list)
    right_transfers: list[RightTransfer] = field(default_factory=list)
    fraction_sales: list[FractionSale] = field(default_factory=list)
    future_trades: list[FutureTrade] = field(default_factory=list)
    typed_events: list[list[LedgerEvent]] = field(default_factory=list)
    statement_events: list[list[CorporateEvent]] = field(default_factory=list)
    prior_losses: list[list[PriorBalance]] = field(default_factory=list)
    income: list[list[IncomeEntry]] = field(default_factory=list)
    payments: list[list[DarfPayment]] = field(default_factory=list)

    def add_notes(self, operations: Sequence[Operation]) -> int:
        """Add the notes of one PDF; return how many had already been read.

        Two notes of one day may have equal trades, so the whole note is compared,
        number included. The folder (broker) is not: the copy may be in another one.
        """
        by_note: dict[str, list[Operation]] = {}
        for op in operations:
            by_note.setdefault(op.source, []).append(op)
        repeated = 0
        for source, ops in by_note.items():
            number = source.rpartition("#")[2]
            key = (number, *(replace(op, source="", broker=None) for op in ops))
            if key in self.notes:
                repeated += 1
            else:
                self.notes[key] = ops
        return repeated


def load_inputs(entries: Sequence[str | Path]) -> Inputs:
    inputs = Inputs()
    per_file = _PerFile()
    for path in input_files(entries):
        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                parsed = parse_operations_csv(path)
                per_file.typed.append(parsed.operations)
                per_file.typed_events.append(parsed.events)
                per_file.prior_losses.append(parsed.prior_losses)
                per_file.payments.append(parsed.payments)
                continue
            if suffix == ".pdf":
                # Notes carry no broker id in correpy; the folder name stands for it.
                notes = parse_sinacor(path, broker=path.parent.name)
                if repeated := per_file.add_notes(notes.operations):
                    inputs.warnings.append(
                        f"{path.name}: {repeated} nota(s) já lida(s) em outro arquivo, "
                        "contada(s) uma vez só"
                    )
                inputs.unsupported.extend(notes.unsupported)
                inputs.warnings.extend(notes.warnings)
                continue
            if suffix == ".xlsx":
                statement = parse_b3_statement(path)
                per_file.statements.append(statement.operations)
                per_file.settlements.extend(statement.settlements)
                per_file.right_transfers.extend(statement.right_transfers)
                per_file.fraction_sales.extend(statement.fraction_sales)
                per_file.future_trades.extend(statement.future_trades)
                per_file.statement_events.append(statement.events)
                per_file.income.append(statement.income)
                inputs.unsupported.extend(statement.unsupported)
                inputs.warnings.extend(statement.warnings)
                continue
        except ParseError as exc:
            # One bad file must not hide the others (spec, edge cases).
            inputs.unsupported.append(str(exc))
            continue
        except Exception as exc:
            # Whatever a broken file raises, the user must learn that it was left out.
            inputs.unsupported.append(
                f"{path.name}: não foi possível ler o arquivo ({type(exc).__name__}: {exc})"
            )
            continue
        inputs.ignored.append(path.name)
    _merge(inputs, per_file)
    futures = _take_futures(inputs)
    _drop_unsupported(inputs)
    _set_aside_unbalanced(inputs)
    inputs.events.extend(futures)
    return inputs


def _take_futures(inputs: Inputs) -> list[FutureEntry]:
    """Take the futures out of the events: they do not depend on any other asset."""
    futures = [event for event in inputs.events if isinstance(event, FutureEntry)]
    inputs.events = [event for event in inputs.events if not isinstance(event, FutureEntry)]
    kept, problems = refuse_broken(futures)
    inputs.unsupported.extend(problems)
    return kept


def _merge(inputs: Inputs, per_file: _PerFile) -> None:
    """Join the files, counting once what more than one of them brings."""
    typed, repeated_ops = merge_files(per_file.typed)
    typed_events, repeated_events = merge_files(per_file.typed_events)
    inputs.prior_losses, repeated_losses = merge_files(per_file.prior_losses)
    # A payment list sent twice is the normal case (the page exports it): no warning.
    inputs.payments, _ = merge_files(per_file.payments)
    if repeated := repeated_ops + repeated_events + repeated_losses:
        inputs.warnings.append(
            f"{repeated} linha(s) iguais em mais de um CSV foram contadas uma vez só; se forem "
            "operações diferentes, junte-as em um único arquivo"
        )
    statement, repeated_ops = merge_files(per_file.statements)
    statement_events, repeated_events = merge_files(per_file.statement_events)
    inputs.income, repeated_income = merge_files(per_file.income)
    if repeated := repeated_ops + repeated_events + repeated_income:
        inputs.warnings.append(
            f"extratos da B3 com períodos sobrepostos: {repeated} linha(s) repetidas foram "
            "contadas uma vez só"
        )
    # Notes and the manual CSV carry costs; the statement copy of the same trade goes.
    notes = [op for ops in per_file.notes.values() for op in ops]
    inputs.operations, report = deduplicate([*typed, *notes], statement)
    inputs.warnings.extend(report)
    inputs.events, report = deduplicate_events(typed_events, statement_events)
    inputs.warnings.extend(report)
    inputs.warnings.extend(_credit_date_warnings(inputs))
    missing = _missing_trades(inputs.operations, per_file.settlements)
    missing = _after_the_balance(inputs, missing)
    inputs.unsupported.extend(_missing_sales([item for item in missing if item.side is Side.SELL]))
    inputs.warnings.extend(_missing_purchases([i for i in missing if i.side is Side.BUY]))
    inputs.unsupported.extend(_missing_rights(inputs.operations, per_file.right_transfers))
    inputs.unsupported.extend(_missing_fractions(inputs.operations, per_file.fraction_sales))
    futures = [event for event in inputs.events if isinstance(event, FutureEntry)]
    inputs.unsupported.extend(missing_futures(per_file.future_trades, futures))


def _credit_date_warnings(inputs: Inputs) -> list[str]:
    """Trades between the ex date, unknown, and the credit date of a statement event."""
    warnings = []
    for event in inputs.events:
        if not isinstance(event, CorporateEvent) or ".xlsx#" not in event.source.lower():
            continue
        if event.kind is EventKind.SUBSCRIPTION:
            continue  # paid by the investor: it has no ex date
        if any(
            op.ticker == event.ticker and event.date - EX_DATE_WINDOW <= op.trade_date < event.date
            for op in inputs.operations
        ):
            warnings.append(
                f"{event.kind} de {event.ticker}: o extrato traz a data do crédito "
                f"({event.date:%d/%m/%Y}), e há negócios nos dias anteriores. Se algum foi feito "
                "a partir da data ex, o custo médio está errado: informe o evento no CSV com a "
                "data ex"
            )
    return warnings


def _missing_trades(
    operations: Sequence[Operation], settlements: Sequence[Settlement]
) -> list[Settlement]:
    """Settlements in Movimentação whose trade is in no other file."""
    trades: dict[tuple[str, object], list[Operation]] = {}
    for op in operations:
        trades.setdefault((op.ticker, op.side), []).append(op)
    return [
        item
        for item in settlements
        if not any(
            op.trade_date <= item.date <= op.trade_date + SETTLEMENT_WINDOW
            for op in trades.get((item.ticker, item.side), [])
        )
    ]


def _after_the_balance(inputs: Inputs, missing: Sequence[Settlement]) -> list[Settlement]:
    """Set apart settlements in the first days after a stated balance.

    The trades of the last days of a year settle in the next one: the balance has them,
    and the files of the new year do not. They may also be new trades, so a note asks.
    """
    stated = [event.date for event in inputs.events if isinstance(event, OpeningPosition)]
    stated += [item.date for item in inputs.prior_losses]
    if not stated:
        return list(missing)
    last = max(stated)
    first_days = [item for item in missing if last < item.date <= last + BALANCE_WINDOW]
    if first_days:
        names = ", ".join(sorted({item.ticker for item in first_days}))
        inputs.warnings.append(
            f"negócios de {names} liquidados nos primeiros dias após o saldo de {last:%d/%m/%Y}: "
            "se foram feitos até essa data, já estão no saldo; se foram feitos depois, faltam no "
            "cálculo e precisam do extrato de Negociação ou das notas"
        )
    return [item for item in missing if item not in first_days]


def _missing_sales(missing: Sequence[Settlement]) -> list[str]:
    """A sale left out may owe tax, so it makes the result incomplete."""
    if not missing:
        return []
    months: dict[str, set[tuple[int, int]]] = {}
    for item in missing:
        months.setdefault(item.ticker, set()).add((item.date.year, item.date.month))
    names = "; ".join(
        f"{ticker} em {', '.join(f'{month:02d}/{year}' for year, month in sorted(months[ticker]))}"
        for ticker in sorted(months)
    )
    return [
        "vendas que aparecem no extrato de Movimentação e não foram calculadas, pelo mês da "
        f"liquidação: {names}. Elas podem ter imposto a pagar: envie também o extrato de "
        "Negociação ou as notas, ou lance-as no CSV"
    ]


def _missing_purchases(missing: Sequence[Settlement]) -> list[str]:
    if not missing:
        return []
    return [
        "o extrato de Movimentação mostra compras que não estão nos outros arquivos "
        f"({', '.join(sorted({item.ticker for item in missing}))}), e a posição e o preço médio "
        "ficam errados sem elas; envie também o extrato de Negociação ou as notas do período"
    ]


def _missing_rights(
    operations: Sequence[Operation], transfers: Sequence[RightTransfer]
) -> list[str]:
    """Rights that changed hands without a trade in the other files: the tax is missing."""
    return [
        f"{item.source}: {'venda' if item.side is Side.SELL else 'compra'} do direito de "
        f"subscrição {item.ticker} sem o valor. O lucro da venda paga imposto: envie o extrato de "
        "Negociação ou a nota, ou lance o negócio no CSV. Venda fora da bolsa é ganho de capital, "
        "isento se o total do mês ficar em até R$ 35 mil (Lei 9.250/1995, art. 22, II), e não é "
        "calculada"
        for item in transfers
        if not any(
            op.ticker == item.ticker
            and op.side is item.side
            and abs(op.trade_date - item.date) <= SETTLEMENT_WINDOW
            for op in operations
        )
    ]


def _missing_fractions(operations: Sequence[Operation], sales: Sequence[FractionSale]) -> list[str]:
    """Auctions of fractions that the user has not typed as a sale yet."""
    return [
        f"{item.source}: venda de fração de {item.ticker} em leilão, por R$ "
        f"{brl_text(item.value)}: é uma venda, e o lucro conta no mês. Lance-a no CSV (tipo venda, "
        f"quantidade {format(item.quantity.normalize(), 'f').replace('.', ',')})"
        for item in dict.fromkeys(sales)
        if not any(
            op.ticker == item.ticker
            and op.side is Side.SELL
            and op.quantity == item.quantity
            and abs(op.trade_date - item.date) <= SETTLEMENT_WINDOW
            for op in operations
        )
    ]


def _drop_unsupported(inputs: Inputs) -> None:
    """Move assets b3-ir cannot compute to ``unsupported``, keeping the others.

    One unsupported ticker must not hide the result of the rest, and its trades,
    events and income must not be half-computed either.
    """
    catalog = load_catalog()
    classes: dict[str, AssetClass] = {}
    heuristics: dict[str, str | None] = {}
    refused: dict[str, str] = {}
    tickers = {op.ticker for op in inputs.operations}
    tickers |= {event.ticker for event in inputs.events}
    tickers |= {event.new_ticker for event in inputs.events if isinstance(event, TickerChange)}
    tickers |= {
        event.underlying
        for event in inputs.events
        if isinstance(event, OptionEvent) and event.underlying
    }
    tickers |= {entry.ticker for entry in inputs.income}
    for ticker in sorted(tickers):
        try:
            classes[ticker], heuristics[ticker] = asset_class_of(
                ticker, catalog.asset_classes, catalog.refused
            )
        except UnsupportedOperationError as exc:
            refused[ticker] = str(exc)
    for event in inputs.events:
        if classes.get(event.ticker) is AssetClass.OPTION and not isinstance(event, OptionEvent):
            # Dropping only the event would turn the later sales into a written option.
            refused[event.ticker] = str(
                UnsupportedOperationError(
                    event.ticker, f"{event.source}: evento de carteira não se aplica a opção"
                )
            )
    _refuse_linked(inputs.events, refused)
    inputs.unsupported.extend(refused.values())
    inputs.operations = [op for op in inputs.operations if op.ticker not in refused]
    inputs.events = [
        _with_class(event, classes, heuristics, inputs.warnings)
        for event in inputs.events
        if event.ticker not in refused
    ]
    kept: list[IncomeEntry] = []
    for entry in inputs.income:
        if entry.ticker in refused:
            continue
        if classes[entry.ticker] is AssetClass.BDR and entry.kind is not IncomeKind.LENDING_FEE:
            # The exemptions of Leis 9.249/1995 and 11.033/2004 do not cover it.
            inputs.unsupported.append(
                f"{entry.source}: rendimento de BDR ({entry.ticker}) vem do exterior e não é "
                "isento; não calculado"
            )
            continue
        if entry.kind is IncomeKind.FII_INCOME and classes[entry.ticker] not in (
            AssetClass.FII,
            AssetClass.FIAGRO,
        ):
            # The exemption of Lei 11.033/2004, art. 3º, III covers only these funds.
            inputs.unsupported.append(
                f"{entry.source}: 'Rendimento' de {entry.ticker} não é de FII nem de Fiagro e "
                "pode ser tributado; não somado, confira no informe de rendimentos"
            )
            continue
        kept.append(entry)
    inputs.income = kept


def _set_aside_unbalanced(inputs: Inputs) -> None:
    """Keep a ticker whose history does not add up from stopping the others.

    A sale without its purchase is the usual case: old notes are missing. The trades
    stay, marked, because their value counts for the exemption limit of the month.
    """
    overrides = load_catalog().asset_classes
    groups = {op.ticker: {op.ticker} for op in inputs.operations}
    for event in inputs.events:
        groups.setdefault(event.ticker, {event.ticker})
    for first, second, _ in _links(inputs.events):
        joined = groups.setdefault(first, {first}) | groups.setdefault(second, {second})
        for ticker in joined:
            groups[ticker] = joined
    # A right may give cost, or the position itself, to the asset subscribed with it.
    for event in inputs.events:
        if isinstance(event, CorporateEvent) and event.kind is EventKind.SUBSCRIPTION:
            right = right_of(event.ticker)
            if right in groups and right not in groups[event.ticker]:
                joined = groups[event.ticker] | groups[right]
                for ticker in joined:
                    groups[ticker] = joined
    rights = {
        op.ticker
        for op in classify(inputs.operations, overrides)[0]
        if op.asset_class is AssetClass.RIGHT
    }
    broken: set[str] = set()
    for tickers in sorted({frozenset(group) for group in groups.values()}, key=sorted):
        operations, _ = classify((o for o in inputs.operations if o.ticker in tickers), overrides)
        try:
            build_ledger(operations, [e for e in inputs.events if e.ticker in tickers])
        except UnsupportedOperationError as exc:
            # Rights do not depend on the history of the asset.
            tickers -= rights
            broken |= tickers
            names = ", ".join(sorted(tickers))
            inputs.unsupported.append(
                f"{exc}. {names} ficou fora do cálculo, exceto day trade; os outros ativos foram "
                "calculados, mas o imposto pode mudar. Corrija o arquivo, envie as notas que "
                "faltam ou informe um saldo_inicial no CSV"
            )
    if not broken:
        return
    inputs.events = [event for event in inputs.events if event.ticker not in broken]
    inputs.operations = [
        replace(op, unknown_cost=True) if op.ticker in broken else op for op in inputs.operations
    ]


def _links(events: Sequence[LedgerEvent]) -> list[tuple[str, str, str]]:
    """Pairs of tickers where the cost of one depends on the other."""
    return [
        (event.ticker, event.new_ticker, "troca de ticker")
        for event in events
        if isinstance(event, TickerChange)
    ] + [
        (event.ticker, event.underlying, "exercício de opção")
        for event in events
        if isinstance(event, OptionEvent) and event.underlying
    ]


def _refuse_linked(events: Sequence[LedgerEvent], refused: dict[str, str]) -> None:
    """Extend the refusal to assets whose cost depends on a refused one."""
    links = _links(events)
    for _ in links:  # a chain of n links needs at most n passes
        for first, second, kind in links:
            for ticker, other in ((first, second), (second, first)):
                if other in refused and ticker not in refused:
                    reason = f"{kind} com {other}, que não é suportado"
                    refused[ticker] = str(UnsupportedOperationError(ticker, reason))


def _with_class(
    event: LedgerEvent,
    classes: dict[str, AssetClass],
    heuristics: dict[str, str | None],
    warnings: list[str],
) -> LedgerEvent:
    """Fill the asset class of events that open a position, recording doubts about it."""
    if isinstance(event, OpeningPosition):
        ticker = event.ticker
        event = replace(event, asset_class=classes[ticker])
    elif isinstance(event, TickerChange):
        ticker = event.new_ticker
        event = replace(event, new_asset_class=classes[ticker])
        old_class, new_class = classes[event.ticker], classes[ticker]
        if old_class is not new_class:
            warnings.append(
                f"{UNVERIFIED}: troca de {event.ticker} ({old_class}) por {ticker} ({new_class}): "
                "a manutenção do custo entre classes diferentes não foi confirmada"
            )
    elif isinstance(event, CorporateEvent) and event.kind is EventKind.SUBSCRIPTION:
        ticker = event.ticker
        event = replace(event, asset_class=classes[ticker])
    elif isinstance(event, OptionEvent) and event.underlying:
        ticker = event.underlying
        event = replace(event, underlying_class=classes[ticker])
    else:
        return event
    warning = heuristics[ticker]
    if warning and warning not in warnings:
        warnings.append(warning)
    return event
