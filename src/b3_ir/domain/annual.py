"""Annual return data (FR-010, research D-R5-1).

Builds what the investor copies into the DIRPF: assets at 31/12 (current and
previous year, at acquisition cost), the monthly variable-income table, exempt
income and income taxed exclusively at source. Form codes (group/code of "Bens e
Direitos", income-type numbers) change with each year's program and were not found
in an official text, so the report names the fields instead of numbering them.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal

from b3_ir import rules
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import (
    AnnualReport,
    AssetEntry,
    IncomeEntry,
    IncomeKind,
    LedgerEvent,
    OpeningPosition,
    Operation,
    PriorBalance,
)
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import ZERO, brl_text

EXEMPT_STOCK_GAINS = "ganhos_acoes_ate_20_mil"
EXEMPT_DIVIDENDS = "dividendos"
EXEMPT_FII_INCOME = "rendimentos_fii"
EXEMPT_LENDING_REFUND = "reembolso_aluguel"
EXCLUSIVE_JCP = "jcp"
EXCLUSIVE_LENDING_FEE = "aluguel_acoes"


def _assets(
    operations: Sequence[Operation], events: Sequence[LedgerEvent], year: int
) -> tuple[AssetEntry, ...]:
    previous = build_ledger(operations, events, until=date(year - 1, 12, 31)).positions
    current = build_ledger(operations, events, until=date(year, 12, 31)).positions
    entries = []
    for ticker in sorted(set(previous) | set(current)):
        before, now = previous.get(ticker), current.get(ticker)
        held_before = before is not None and before.quantity > ZERO
        held_now = now is not None and now.quantity > ZERO
        if not (held_before or held_now):
            continue
        reference = now or before
        assert reference is not None
        entries.append(
            AssetEntry(
                ticker=ticker,
                asset_class=reference.asset_class,
                quantity=now.quantity if now else ZERO,
                cost_previous_year=before.total_cost if before else ZERO,
                cost=now.total_cost if now else ZERO,
            )
        )
    return tuple(entries)


def _opening_warnings(events: Sequence[LedgerEvent], year: int) -> list[str]:
    """Year-ends before an opening position: the holding there is unknown, not zero."""
    warnings = []
    for event in events:
        if not isinstance(event, OpeningPosition):
            continue
        unknown = [day for day in (date(year - 1, 12, 31), date(year, 12, 31)) if day < event.date]
        if unknown:
            days = " e ".join(f"{day:%d/%m/%Y}" for day in unknown)
            warnings.append(
                f"o saldo inicial de {event.ticker} é de {event.date:%d/%m/%Y}: a situação em "
                f"{days} não é conhecida e não consta deste relatório; use sua declaração anterior"
            )
    return warnings


def _percent(rate: Decimal) -> str:
    """0.175 -> "17,5%"."""
    return f"{(rate * 100).normalize():f}".replace(".", ",") + "%"


def _income_warnings(income: Sequence[IncomeEntry], year: int) -> list[str]:
    warnings: list[str] = []
    if any(i.kind is IncomeKind.FII_INCOME for i in income):
        warnings.append(
            "rendimentos de FII são isentos só se o fundo tiver ao menos 100 cotistas e você "
            "tiver menos de 10% das cotas (Lei 11.033/2004, art. 3º, III e § 1º); confira"
        )
    jcp = [i for i in income if i.kind is IncomeKind.JCP]
    if jcp:
        rate, _ = rules.decimal_rule("jcp_withholding_rate", jcp[0].payment_date)
        warnings.append(
            f"JCP é tributado exclusivamente na fonte ({_percent(rate)} em {year}); confira no "
            "informe de rendimentos se o valor do extrato é bruto ou líquido"
        )
    if any(i.kind is IncomeKind.LENDING_FEE for i in income):
        warnings.append(
            "a remuneração do aluguel de ações é tributada na fonte, como renda fixa (IN RFB "
            "1.585/2015, art. 73), e se declara pelo valor líquido; confira no informe de "
            "rendimentos da B3 se o valor do extrato já é o líquido"
        )
    if any(i.kind is IncomeKind.LENDING_REFUND for i in income):
        warnings.append(
            f"{rules.UNVERIFIED}: o reembolso de proventos de ações alugadas é isento do imposto "
            "na fonte (IN RFB 1.585/2015, art. 74), mas não foi achado texto oficial que diga em "
            "qual campo declará-lo; siga o informe de reembolso da B3"
        )
    try:
        threshold, _ = rules.decimal_rule("dividend_monthly_threshold", date(year, 1, 1))
    except UnsupportedOperationError:
        return warnings  # no withholding on dividends before 2026
    # The limit is per payer: PETR3 and PETR4 are one company, told by the root.
    per_month: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    tickers: dict[str, set[str]] = defaultdict(set)
    for item in income:
        if item.kind is IncomeKind.DIVIDEND:
            root = item.ticker[:4]
            per_month[(root, item.payment_date.month)] += item.gross
            tickers[root].add(item.ticker)
    for (root, month), total in sorted(per_month.items()):
        if total > threshold:
            warnings.append(
                f"dividendos de {', '.join(sorted(tickers[root]))} em {year}-{month:02d} somam R$ "
                f"{brl_text(total)}, acima de R$ {brl_text(threshold)}: há retenção "
                "de 10% na fonte (Lei 9.250/1995, art. 6º-A); o limite é por empresa"
            )
    return warnings


def _when_received(name: str, total: Decimal) -> dict[str, Decimal]:
    """Most people never lend shares: the line shows up only for those who do."""
    return {name: total} if total else {}


def build_annual_report(
    operations: Sequence[Operation],
    events: Sequence[LedgerEvent],
    income: Iterable[IncomeEntry],
    year: int,
    prior_losses: Sequence[PriorBalance] = (),
) -> AnnualReport:
    """Annual return data for ``year`` from classified operations, events and income."""
    ledger = build_ledger(operations, events, until=date(year, 12, 31))
    months = assess_years(ledger.realized, year, prior_losses)[year]

    in_year = [i for i in income if i.payment_date.year == year]

    def total(kind: IncomeKind) -> Decimal:
        return sum((i.gross for i in in_year if i.kind is kind), ZERO)

    # Month warnings stay on each month of monthly_table; these are the year's own.
    warnings = [
        *_opening_warnings(events, year),
        *_income_warnings(in_year, year),
        *ledger.warnings,
    ]
    warnings.append(
        "os códigos das fichas (grupo/código, tipo de rendimento) mudam a cada ano: "
        "use os nomes deste relatório para localizá-los no programa da Receita"
    )

    return AnnualReport(
        year=year,
        assets=_assets(operations, events, year),
        monthly_table=tuple(months),
        exempt_income={
            EXEMPT_STOCK_GAINS: sum((m.exempt for m in months), ZERO),
            EXEMPT_DIVIDENDS: total(IncomeKind.DIVIDEND),
            EXEMPT_FII_INCOME: total(IncomeKind.FII_INCOME),
            **_when_received(EXEMPT_LENDING_REFUND, total(IncomeKind.LENDING_REFUND)),
        },
        exclusive_income={
            EXCLUSIVE_JCP: total(IncomeKind.JCP),
            **_when_received(EXCLUSIVE_LENDING_FEE, total(IncomeKind.LENDING_FEE)),
        },
        warnings=tuple(warnings),
    )
