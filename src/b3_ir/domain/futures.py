"""Results of futures contracts (specs/013-futures).

The result of a contract is the sum of its daily adjustments, from opening to closing,
and it counts in the month of the closing, not in the months the money was received
(Lei 11.051/2004, art. 32, §§ 1º and 2º, II; IN RFB 1.585/2015, art. 61).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from b3_ir.domain.future_entries import FutureEntry, FutureEntryKind, expiry_month
from b3_ir.domain.models import AssetClass, TradeType
from b3_ir.domain.positions import RealizedResult
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO, brl_text
from b3_ir.rules import UNVERIFIED

PositionKey = tuple[str, str]  # contract and broker


@dataclass(slots=True)
class OpenFuture:
    """Adjustments of a position that did not end yet; no tax on them so far."""

    ticker: str
    broker: str
    since: date  # first row
    adjustments: Decimal = ZERO
    costs: Decimal = ZERO


@dataclass
class FuturesOutcome:
    realized: list[RealizedResult] = field(default_factory=list)
    open: list[OpenFuture] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def position_key(entry: FutureEntry) -> PositionKey:
    return entry.ticker, " ".join((entry.broker or "").split()).casefold()


def _realized(
    entry: FutureEntry, trade_type: TradeType, adjustments: Decimal, costs: Decimal
) -> RealizedResult:
    return RealizedResult(
        date=entry.date,
        ticker=entry.ticker,
        asset_class=AssetClass.FUTURE,
        trade_type=trade_type,
        sale_value=adjustments,  # there is no sale: the difference to the result is the costs
        result=adjustments - costs,
        irrf=entry.irrf,
    )


def _release(entry: FutureEntry, held: OpenFuture | None) -> OpenFuture:
    label = f"encerramento parcial de {entry.ticker} em {entry.date:%d/%m/%Y}"
    if held is None:
        raise UnsupportedOperationError(
            label, "não há linhas futuro_ajuste antes dele; lance primeiro os ajustes da posição"
        )
    if entry.costs > held.costs:
        raise UnsupportedOperationError(
            label,
            f"custos de R$ {brl_text(entry.costs)}, mas as linhas futuro_ajuste só somam "
            f"R$ {brl_text(held.costs)}",
        )
    held.adjustments -= entry.amount
    held.costs -= entry.costs
    return held


def settle_futures(entries: Iterable[FutureEntry]) -> FuturesOutcome:
    """Replay the rows by date; rows of the same day keep the order they were typed in."""
    outcome = FuturesOutcome()
    positions: dict[PositionKey, OpenFuture] = {}
    without_costs: set[str] = set()
    for entry in sorted(entries, key=lambda e: e.date):
        if entry.kind is FutureEntryKind.DAY_TRADE:
            result = _realized(entry, TradeType.DAY, entry.amount, entry.costs)
        else:
            key = position_key(entry)
            held = positions.get(key)
            if entry.kind is FutureEntryKind.PARTIAL_CLOSE:
                held = _release(entry, held)
                result = _realized(entry, TradeType.SWING, entry.amount, entry.costs)
            else:
                if held is None:
                    held = OpenFuture(entry.ticker, entry.broker or "", entry.date)
                    if entry.kind is FutureEntryKind.CLOSE:
                        outcome.warnings.append(_single_row(entry))
                    else:
                        positions[key] = held
                held.adjustments += entry.amount
                held.costs += entry.costs
                if entry.kind is FutureEntryKind.ADJUSTMENT:
                    continue
                positions.pop(key, None)
                result = _realized(entry, TradeType.SWING, held.adjustments, held.costs)
                if (held.since.year, held.since.month) != (entry.date.year, entry.date.month):
                    outcome.warnings.append(_across_months(held, entry))
        outcome.realized.append(result)
        if entry.kind is not FutureEntryKind.PARTIAL_CLOSE and result.sale_value == result.result:
            without_costs.add(entry.ticker)
    outcome.open = [positions[key] for key in sorted(positions)]
    outcome.warnings.extend(_still_open(held) for held in outcome.open)
    if outcome.open:
        outcome.warnings.append(
            f"{UNVERIFIED}: não foi achado texto oficial que diga se um contrato futuro em aberto "
            "em 31/12 vai em Bens e Direitos; ele não está na lista de bens deste programa"
        )
    if without_costs:
        outcome.warnings.append(
            f"futuros sem custos informados ({', '.join(sorted(without_costs))}): as taxas da nota "
            "diminuem o lucro; confira a coluna custos"
        )
    return outcome


def _single_row(entry: FutureEntry) -> str:
    return (
        f"{entry.ticker} encerrado em {entry.date:%d/%m/%Y} sem linhas futuro_ajuste antes: o "
        f"valor de R$ {brl_text(entry.amount)} foi tomado como a soma de todos os ajustes, da "
        "abertura ao encerramento; confira"
    )


def _across_months(held: OpenFuture, entry: FutureEntry) -> str:
    return (
        f"{entry.ticker}: os ajustes desde {held.since:%d/%m/%Y} contam todos em "
        f"{entry.date:%m/%Y}, mês do encerramento (IN RFB 1.585/2015, art. 61). Se parte dos "
        "contratos foi encerrada em um mês anterior, informe-a com futuro_parcial"
    )


def _still_open(held: OpenFuture) -> str:
    year, month = expiry_month(held.ticker)
    return (
        f"{held.ticker} em aberto, com ajustes de R$ {brl_text(held.adjustments)} e custos de "
        f"R$ {brl_text(held.costs)} ainda fora do imposto: eles contam no mês do encerramento. O "
        f"contrato vence em {month:02d}/{year}; se já foi encerrado, lance futuro_encerramento"
    )


def refuse_broken(entries: Iterable[FutureEntry]) -> tuple[list[FutureEntry], list[str]]:
    """Drop the positions that do not add up, keeping day trades and the other positions."""
    entries = list(entries)
    groups: dict[PositionKey, list[FutureEntry]] = defaultdict(list)
    for entry in entries:
        if entry.kind is not FutureEntryKind.DAY_TRADE:
            groups[position_key(entry)].append(entry)
    broken: set[PositionKey] = set()
    problems = []
    for key, group in groups.items():
        try:
            settle_futures(group)
        except UnsupportedOperationError as exc:
            broken.add(key)
            problems.append(
                f"{exc}. A posição em {key[0]} ficou fora do cálculo, exceto day trade; o imposto "
                "pode mudar"
            )
    kept = [
        entry
        for entry in entries
        if entry.kind is FutureEntryKind.DAY_TRADE or position_key(entry) not in broken
    ]
    return kept, problems
