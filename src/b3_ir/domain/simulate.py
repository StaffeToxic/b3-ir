"""Tax effect of hypothetical sales on the month they fall in (spec 003, US5).

An estimate, not advice: broker costs and IRRF are only the ones given by the caller.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from b3_ir.domain.classify import classify
from b3_ir.domain.costs import allocate_costs
from b3_ir.domain.explain import MonthExplanation, explain
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import (
    AssetClass,
    LedgerEvent,
    Operation,
    OptionEvent,
    PriorBalance,
    Side,
    TickerChange,
    TradeType,
)
from b3_ir.errors import B3IRError
from b3_ir.money import ZERO

SOURCE = "simulação"


@dataclass(frozen=True, slots=True)
class HypotheticalSale:
    ticker: str
    quantity: Decimal
    unit_price: Decimal

    def __post_init__(self) -> None:
        if self.quantity <= ZERO:
            raise ValueError(f"quantidade deve ser positiva: {self.quantity}")
        if self.unit_price <= ZERO:
            raise ValueError(f"preço deve ser positivo: {self.unit_price}")

    @property
    def gross_value(self) -> Decimal:
        return self.quantity * self.unit_price


@dataclass(frozen=True, slots=True)
class ExemptionRoom:
    """Stock sales of the month against the exemption limit (stocks only)."""

    limit: Decimal
    sales_before: Decimal
    sales_after: Decimal
    crossed: bool  # by the simulated sales
    remaining: Decimal  # still sellable in the month within the limit, after the simulation


@dataclass(frozen=True, slots=True)
class Simulation:
    date: date
    sales: tuple[HypotheticalSale, ...]
    costs: Decimal
    irrf: Decimal
    day_trades: tuple[str, ...]  # tickers bought on the same day, computed as day trade
    before: MonthExplanation
    after: MonthExplanation
    tax_difference: Decimal
    exemption: ExemptionRoom


def simulate(
    operations: Sequence[Operation],
    events: Sequence[LedgerEvent],
    sales: Sequence[HypotheticalSale],
    day: date,
    costs: Decimal = ZERO,
    irrf: Decimal = ZERO,
    asset_classes: Mapping[str, AssetClass] | None = None,
    prior_losses: Sequence[PriorBalance] = (),
) -> Simulation:
    """Compare the month of ``day`` with and without ``sales``.

    ``operations`` come before classification: a sale on the day of a purchase changes
    which trades are day trades.
    """
    if not sales:
        raise B3IRError("informe ao menos uma venda para simular")
    if costs < ZERO or irrf < ZERO:
        raise B3IRError("custos e IRRF não podem ser negativos")
    real, _ = classify(operations, asset_classes)
    _check_sales(real, events, sales, day)

    hypothetical = allocate_costs([_operation(sale, day, operations) for sale in sales], costs)
    # IRRF is pooled in the month, so which sale carries it makes no difference.
    hypothetical[0] = replace(hypothetical[0], irrf=irrf)
    changed, _ = classify([*operations, *hypothetical], asset_classes)

    before = explain(build_ledger(real, events).realized, day.year, day.month, prior_losses)
    after = explain(build_ledger(changed, events).realized, day.year, day.month, prior_losses)
    limit = after.exemption.limit
    sold_before, sold_after = before.exemption.stock_sales, after.exemption.stock_sales
    return Simulation(
        date=day,
        sales=tuple(sales),
        costs=costs,
        irrf=irrf,
        day_trades=tuple(
            sorted(
                {
                    op.ticker
                    for op in changed
                    if op.source == SOURCE and op.trade_type is TradeType.DAY
                }
            )
        ),
        before=before,
        after=after,
        tax_difference=after.payment.tax_due - before.payment.tax_due,
        exemption=ExemptionRoom(
            limit=limit,
            sales_before=sold_before,
            sales_after=sold_after,
            crossed=sold_before <= limit < sold_after,
            remaining=max(limit - sold_after, ZERO),
        ),
    )


def _operation(sale: HypotheticalSale, day: date, operations: Sequence[Operation]) -> Operation:
    # Day trade needs the same broker on both sides; the user does not name one, so the
    # sale is taken as made where the ticker was bought that day.
    brokers = [
        op.broker
        for op in operations
        if op.ticker == sale.ticker and op.trade_date == day and op.side is Side.BUY
    ]
    return Operation(
        trade_date=day,
        settlement_date=day + timedelta(days=2),
        ticker=sale.ticker,
        side=Side.SELL,
        quantity=sale.quantity,
        unit_price=sale.unit_price,
        costs=ZERO,
        irrf=ZERO,
        source=SOURCE,
        broker=brokers[-1] if brokers else None,
    )


def _tickers(event: LedgerEvent) -> tuple[str | None, ...]:
    if isinstance(event, OptionEvent):
        return event.ticker, event.underlying
    if isinstance(event, TickerChange):
        return event.ticker, event.new_ticker
    return (event.ticker,)


def _check_sales(
    operations: Sequence[Operation],
    events: Sequence[LedgerEvent],
    sales: Sequence[HypotheticalSale],
    day: date,
) -> None:
    wanted: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for sale in sales:
        wanted[sale.ticker] += sale.quantity
    for ticker in wanted:
        dates = [op.trade_date for op in operations if op.ticker == ticker]
        dates += [event.date for event in events if ticker in _tickers(event)]
        latest = max(dates, default=day)
        if day < latest:
            raise B3IRError(
                f"a data da simulação ({day:%d/%m/%Y}) é anterior à última operação de "
                f"{ticker} ({latest:%d/%m/%Y})"
            )
    positions = build_ledger(operations, events, until=day).positions
    for ticker, quantity in wanted.items():
        position = positions.get(ticker)
        held = position.quantity if position else ZERO
        if quantity > held:
            raise B3IRError(
                f"venda simulada de {quantity:f} {ticker}, mas a posição em "
                f"{day:%d/%m/%Y} é de {held.normalize():f}"
            )
