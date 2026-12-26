"""What to settle before copying the values to the annual return."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from b3_ir import rules
from b3_ir.domain.darfs import DarfState, DarfStatus
from b3_ir.domain.filing_guide import FilingGuide, Step
from b3_ir.domain.models import AnnualReport, AssetClass, IncomeEntry, IncomeKind, Operation
from b3_ir.money import ZERO, brl_text


class CheckLevel(StrEnum):
    ERROR = "erro"  # changes the values of the return
    ATTENTION = "atencao"
    OK = "ok"


@dataclass(frozen=True, slots=True)
class CheckItem:
    level: CheckLevel
    title: str
    details: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ReadNotes:
    """What reading the files left behind."""

    unsupported: Sequence[str] = ()
    warnings: Sequence[str] = ()
    ignored: Sequence[str] = ()


def _check(level: CheckLevel, details: Sequence[str], problem: str, fine: str) -> CheckItem:
    if details:
        return CheckItem(level, problem, tuple(details))
    return CheckItem(CheckLevel.OK, fine)


def build_checklist(
    report: AnnualReport,
    guide: FilingGuide,
    operations: Sequence[Operation],
    income: Sequence[IncomeEntry],
    darfs: Sequence[DarfStatus],
    notes: ReadNotes,
    today: date,
) -> list[CheckItem]:
    """Problems first, then warnings, then what was checked and is fine."""
    year = report.year
    of_year = [status for status in darfs if status.darf.period.startswith(f"{year:04d}-")]
    items = [
        _check(
            CheckLevel.ERROR,
            notes.unsupported,
            "Itens fora do cálculo",
            "Todos os arquivos foram lidos",
        ),
        _check(
            CheckLevel.ERROR,
            [
                f"{entry.title}: falta {value.label.lower()}"
                for entry in guide.entries
                if entry.step is Step.ASSETS
                for value in entry.values
                if value.amount is None
            ],
            "Valores que o b3-ir não conhece",
            "Todos os bens têm os dois valores de 31/12",
        ),
        _check(
            CheckLevel.ERROR,
            [
                f"{s.darf.period}: R$ {brl_text(s.remaining)}, venceu em {s.darf.due_date:%d/%m/%Y}"
                for s in of_year
                if s.state is DarfState.OVERDUE
            ],
            "DARFs vencidos sem pagamento informado",
            "Nenhum DARF vencido",
        ),
        _check(
            CheckLevel.ATTENTION,
            [f"{s.darf.period}: {note}" for s in of_year for note in s.notes],
            "Pagamentos de DARF para conferir",
            "Pagamentos informados batem com os DARFs",
        ),
        _check(
            CheckLevel.ATTENTION,
            notes.warnings,
            "Avisos da leitura dos arquivos",
            "Nenhum outro aviso na leitura dos arquivos"
            if notes.unsupported
            else "Nenhum aviso na leitura dos arquivos",
        ),
        _check(
            CheckLevel.ATTENTION,
            [
                f"{month.month}: {_plain(warning)}"
                for month in report.monthly_table
                for warning in month.warnings
                if warning.startswith(rules.UNVERIFIED)
            ],
            "Regras sem confirmação oficial",
            "Todas as regras usadas têm fonte confirmada",
        ),
        _check(
            CheckLevel.ATTENTION,
            _without_costs(operations, year),
            "Negócios sem custos da corretora",
            "Todos os negócios têm custos",
        ),
        _check(
            CheckLevel.ATTENTION,
            [f"{entry.title}: {entry.notes[0]}" for entry in guide.entries if not entry.verified],
            "Campos da declaração a confirmar",
            "Todos os campos têm o nome confirmado no manual da Receita",
        ),
        _check(
            CheckLevel.ATTENTION,
            _income_details(report, income),
            "Proventos para conferir",
            "Proventos lidos",
        ),
        _check(
            CheckLevel.ATTENTION,
            [
                warning
                for month in report.monthly_table
                for warning in month.warnings
                if warning.startswith("saldo de IRRF")
            ],
            "IRRF que sobrou no ano",
            "Nenhum IRRF sem uso no fim do ano",
        ),
        _check(
            CheckLevel.ATTENTION,
            [f"Faltam negócios até 31/12/{year}: refaça a conferência em janeiro."]
            if today <= date(year, 12, 31)
            else [],
            "O ano ainda não terminou",
            "Ano encerrado",
        ),
    ]
    if notes.ignored:
        items.append(CheckItem(CheckLevel.ATTENTION, "Arquivos ignorados", tuple(notes.ignored)))
    order = list(CheckLevel)
    return sorted(items, key=lambda item: order.index(item.level))


def _plain(warning: str) -> str:
    text = warning.removeprefix(f"{rules.UNVERIFIED}: ")
    if text == "regras não confirmadas: money_rounding":
        return "o último centavo pode variar: a norma não diz como arredondar o imposto"
    return text


def _without_costs(operations: Sequence[Operation], year: int) -> list[str]:
    tickers: dict[str, int] = {}
    for op in operations:
        # Earlier purchases matter too: they set the average cost.
        if op.costs == ZERO and not op.exercise and op.trade_date.year <= year:
            tickers[op.ticker] = tickers.get(op.ticker, 0) + 1
    if not tickers:
        return []
    names = ", ".join(f"{ticker} ({count})" for ticker, count in sorted(tickers.items()))
    return [
        f"{names}. Sem corretagem e taxas, o custo fica menor e o lucro, maior. O extrato da B3 "
        "não traz esses valores; as notas de corretagem trazem."
    ]


def _income_details(report: AnnualReport, income: Sequence[IncomeEntry]) -> list[str]:
    received = [item for item in income if item.payment_date.year == report.year]
    pays = (AssetClass.STOCK, AssetClass.FII, AssetClass.FIAGRO)
    holders = [a.ticker for a in report.assets if a.asset_class in pays]
    if holders and not received:
        return [
            "Nenhum dividendo, JCP ou rendimento foi lido. Se você recebeu algum, envie o extrato "
            "de Movimentação da B3."
        ]
    if any(item.kind is IncomeKind.JCP for item in received):
        return ["Confira cada JCP com o informe de rendimentos: o extrato pode trazer o líquido."]
    return []
