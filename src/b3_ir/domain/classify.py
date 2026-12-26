"""Asset class and day-trade classification (FR-005, FR-006)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

from b3_ir.domain.future_entries import is_future
from b3_ir.domain.models import AssetClass, Operation, Side, TradeType
from b3_ir.domain.option_codes import is_option
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO
from b3_ir.rules import UNVERIFIED

# Tickers ending in 11 can be FIIs, ETFs or stock units. Known ETFs and units are
# listed here; any other *11 ticker is treated as FII with a warning, and the user
# can override it. Offline source to replace this list: research R4.
KNOWN_ETFS = frozenset(
    {
        "BOVA11", "BOVV11", "BRAX11", "DIVO11", "ECOO11", "FIND11", "GOLD11", "GOVE11",
        "HASH11", "IVVB11", "MATB11", "NASD11", "PIBB11", "SMAL11", "SPXI11", "WRLD11",
        "XINA11",
    }
)  # fmt: skip
KNOWN_UNITS = frozenset(
    {
        "ALUP11", "BPAC11", "BRBI11", "ENGI11", "IGTI11", "KLBN11", "SANB11", "SAPR11",
        "TAEE11",
    }
)  # fmt: skip

_STOCK = re.compile(r"^[A-Z]{4}([3-8])$")
_BDR = re.compile(r"^[A-Z0-9]{4}3[1-9]$")
_ELEVEN = re.compile(r"^[A-Z]{4}11$")
_STOCK_RIGHT = re.compile(r"^[A-Z]{4}[12]$")
_FUND_RIGHT = re.compile(r"^[A-Z]{4}12$")
# Ending of the code of a right -> ending of the asset it gives.
ASSET_OF_RIGHT = {"1": "3", "2": "4", "12": "11"}
_RIGHT_OF_ASSET = {asset: right for right, asset in ASSET_OF_RIGHT.items()}


def right_of(ticker: str) -> str | None:
    """Code of the right to subscribe ``ticker``: HGLG11 -> HGLG12."""
    ending = _RIGHT_OF_ASSET.get(ticker[4:])
    return ticker[:4] + ending if ending else None


def asset_class_of(
    ticker: str,
    overrides: Mapping[str, AssetClass] | None = None,
    refused: Mapping[str, str] | None = None,
) -> tuple[AssetClass, str | None]:
    """Return the asset class and, when it came from a heuristic, a warning.

    ``refused`` maps tickers known to be out of scope to the reason shown to the user.
    """
    if refused and ticker in refused:
        raise UnsupportedOperationError(ticker, refused[ticker])
    base = f"{ticker[:4]}11"
    if overrides and ticker in overrides:
        asset_class = overrides[ticker]
        if asset_class is AssetClass.RIGHT and overrides.get(base) is AssetClass.FIAGRO:
            return asset_class, _fiagro_right(ticker)
        return asset_class, None
    if is_future(ticker):
        raise UnsupportedOperationError(
            ticker,
            "contrato futuro não entra como compra ou venda: lance os ajustes da nota no CSV, com "
            "os tipos futuro_day_trade, futuro_ajuste e futuro_encerramento",
        )
    if _STOCK.match(ticker) or ticker in KNOWN_UNITS:
        return AssetClass.STOCK, None
    if ticker in KNOWN_ETFS:
        return AssetClass.ETF, None
    if _BDR.match(ticker):
        return AssetClass.BDR, None
    if _ELEVEN.match(ticker):
        return AssetClass.FII, f"{ticker} classificado como FII por heurística; confirme"
    if _STOCK_RIGHT.match(ticker):
        return AssetClass.RIGHT, None
    if _FUND_RIGHT.match(ticker):
        if refused and base in refused:
            raise UnsupportedOperationError(ticker, refused[base])
        if overrides and overrides.get(base) is AssetClass.FIAGRO:
            return AssetClass.RIGHT, _fiagro_right(ticker)
        return (
            AssetClass.RIGHT,
            f"{ticker} classificado como direito de subscrição pelo código; confirme",
        )
    if is_option(ticker):
        return AssetClass.OPTION, None
    raise UnsupportedOperationError(ticker, "classe de ativo fora do escopo")


def _fiagro_right(ticker: str) -> str:
    return (
        f"{UNVERIFIED}: {ticker}: direito de Fiagro calculado como o de FII (15%); a Solução de "
        "Consulta Cosit 166/2021 só cita direitos de FII e de ações"
    )


def _broker_key(op: Operation) -> str:
    """Same institution despite case and spacing ("XP " and "xp")."""
    return " ".join((op.broker or "").split()).casefold()


def _broker_warnings(groups: Mapping[tuple[date, str, str], Sequence[Operation]]) -> list[str]:
    """Same-day purchase and sale kept apart because the broker differs or is missing."""
    by_day: dict[tuple[date, str], list[tuple[str, set[Side]]]] = defaultdict(list)
    for (day, ticker, _), ops in groups.items():
        name = ops[0].broker or "sem corretora"
        by_day[day, ticker].append((name, {op.side for op in ops}))
    warnings = []
    for (day, ticker), brokers in by_day.items():
        apart = any(
            Side.BUY in first and Side.SELL in second
            for i, (_, first) in enumerate(brokers)
            for j, (_, second) in enumerate(brokers)
            if i != j
        )
        if apart:
            names = ", ".join(name for name, _ in brokers)
            warnings.append(
                f"{ticker} em {day:%d/%m/%Y}: compra e venda no mesmo dia com corretoras "
                f"diferentes ({names}), por isso não contadas como day trade entre si. Se foi na "
                "mesma corretora, use o mesmo nome nos dois registros"
            )
    return warnings


def _split(op: Operation, day_qty: Decimal) -> list[Operation]:
    """Split ``op`` into a day-trade slice of ``day_qty`` and a swing slice with the rest.

    Costs and IRRF are scaled multiplying before dividing, and the swing slice takes
    the exact remainder, so the slices always add up to the original operation.
    """
    if day_qty == op.quantity:
        return [replace(op, trade_type=TradeType.DAY)]
    if day_qty == ZERO:
        return [replace(op, trade_type=TradeType.SWING)]
    day_costs = op.costs * day_qty / op.quantity
    day_irrf = op.irrf * day_qty / op.quantity
    return [
        replace(op, quantity=day_qty, costs=day_costs, irrf=day_irrf, trade_type=TradeType.DAY),
        replace(
            op,
            quantity=op.quantity - day_qty,
            costs=op.costs - day_costs,
            irrf=op.irrf - day_irrf,
            trade_type=TradeType.SWING,
        ),
    ]


def _split_day(ops: list[Operation]) -> list[Operation]:
    """Split one ticker's operations of one day into day-trade and swing slices.

    The matched quantity is min(bought, sold); it is taken from buys and sells in
    the order they appear (IN RFB 1.585/2015, art. 65, § 3º); the rest is swing trade.
    """
    bought = sum((op.quantity for op in ops if op.side is Side.BUY), ZERO)
    sold = sum((op.quantity for op in ops if op.side is Side.SELL), ZERO)
    matched = min(bought, sold)
    left = {Side.BUY: matched, Side.SELL: matched}
    result: list[Operation] = []
    for op in ops:
        day_qty = min(op.quantity, left[op.side])
        left[op.side] -= day_qty
        result.extend(_split(op, day_qty))
    return result


def classify(
    operations: Iterable[Operation], overrides: Mapping[str, AssetClass] | None = None
) -> tuple[list[Operation], list[str]]:
    """Fill asset_class and trade_type.

    Returns the operations grouped by (day, ticker, broker) in order of first appearance,
    with day-trade and swing slices split, plus classification warnings.
    """
    warnings: list[str] = []
    seen_warnings: set[str] = set()
    groups: dict[tuple[date, str, str], list[Operation]] = defaultdict(list)
    order: list[tuple[date, str, str]] = []
    exercises: list[Operation] = []
    for op in operations:
        asset_class, warning = asset_class_of(op.ticker, overrides)
        if warning and warning not in seen_warnings:
            seen_warnings.add(warning)
            warnings.append(warning)
        if op.exercise:
            exercises.append(replace(op, asset_class=asset_class, trade_type=TradeType.SWING))
            continue
        key = (op.trade_date, op.ticker, _broker_key(op))
        if key not in groups:
            order.append(key)
        groups[key].append(replace(op, asset_class=asset_class))

    warnings.extend(_broker_warnings(groups))
    classified: list[Operation] = []
    for key in order:
        classified.extend(_split_day(groups[key]))
    return classified + exercises, warnings


def require_classified(operations: Sequence[Operation]) -> None:
    for op in operations:
        if op.asset_class is None or op.trade_type is None:
            raise ValueError(f"operação não classificada: {op.ticker} em {op.trade_date}")
