"""Printable report of one year: plain HTML, no scripts and nothing loaded from outside."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from html import escape

from b3_ir.domain.checklist import CheckLevel
from b3_ir.domain.darfs import DarfState, DarfStatus
from b3_ir.domain.filing_guide import GuideEntry, Step
from b3_ir.domain.panel import YearPanel
from b3_ir.overview import Overview, YearView
from b3_ir.report.text import brl

NOTICE = (
    "O b3-ir não é consultoria tributária. Confira todos os valores; a responsabilidade pela "
    "declaração é sua."
)
STEP_TITLES = {
    Step.ASSETS: "Patrimônio",
    Step.INCOME: "Rendimentos",
    Step.MONTHLY: "Renda variável",
}
STATE_LABELS = {
    DarfState.PAID: "Pago",
    DarfState.DUE: "A vencer",
    DarfState.OVERDUE: "Vencido",
}
GROUP_LABELS = {"comum": "Comum", "day_trade": "Day trade", "fii": "FII e Fiagro"}
LEVEL_LABELS = {
    CheckLevel.ERROR: "Resolver",
    CheckLevel.ATTENTION: "Conferir",
    CheckLevel.OK: "Certo",
}
_STYLE = """
@page { size: A4; margin: 16mm; }
body { font: 13px/1.45 system-ui, "Segoe UI", Roboto, sans-serif; color: #171717;
  background: #fff; max-width: 900px; margin: 24px auto; padding: 0 16px; }
h1 { font-size: 22px; margin: 0 0 4px; } h2 { font-size: 16px; margin: 24px 0 8px; }
p { margin: 0 0 8px; } .note { color: #555; }
table { width: 100%; border-collapse: collapse; margin-bottom: 8px; }
th, td { text-align: left; vertical-align: top; padding: 5px 6px; border-bottom: 1px solid #ddd; }
th { font-size: 11px; color: #555; } .num { text-align: right; white-space: nowrap; }
tr { break-inside: avoid; } h2 { break-after: avoid; }
"""

Cell = str | Decimal


def _table(header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> str:
    """Decimal cells are amounts: formatted and right-aligned."""
    body = []
    numeric: set[int] = set()
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            if isinstance(cell, Decimal):
                numeric.add(index)
                cells.append(f'<td class="num">{escape(brl(cell))}</td>')
            else:
                cells.append(f"<td>{escape(cell)}</td>")
        body.append(f"<tr>{''.join(cells)}</tr>")
    head = "".join(
        f'<th class="num">{escape(name)}</th>' if index in numeric else f"<th>{escape(name)}</th>"
        for index, name in enumerate(header)
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def _month(text: str) -> str:
    year, number = text.split("-")
    return f"{number}/{year}"


def report_body(overview: Overview, view: YearView) -> str:
    """The report without the page around it, so the web page can print it too."""
    year = view.report.year
    darfs = [s for s in overview.darfs if s.darf.period.startswith(f"{year:04d}-")]
    parts = [
        f"<h1>Imposto de renda da bolsa: {year}</h1>",
        f'<p class="note">Gerado pelo b3-ir em {overview.today:%d/%m/%Y}. {escape(NOTICE)}</p>',
        "<h2>Conferência</h2>",
        _table(
            ("Situação", "Item", "Detalhe"),
            [
                (LEVEL_LABELS[c.level], c.title, " | ".join(c.details))
                for c in view.checks
                if c.level is not CheckLevel.OK
            ],
        ),
        "<h2>DARFs</h2>",
        _darfs(darfs, overview.today),
        "<h2>Resultado por mês</h2>",
        _months(view.panel),
    ]
    for step, title in STEP_TITLES.items():
        entries = [entry for entry in view.guide.entries if entry.step is step]
        parts.append(f"<h2>Declaração: {escape(title)}</h2>")
        parts.append(_entries(entries) if entries else "<p>Nada a declarar aqui.</p>")
    if view.guide.notice:
        parts.append(f'<p class="note">{escape(view.guide.notice)}</p>')
    return "\n".join(parts)


def _darfs(darfs: Sequence[DarfStatus], today: date) -> str:
    if not darfs:
        return "<p>Nenhum DARF no ano.</p>"
    table = _table(
        ("Mês", "Vencimento", "Valor", "Pago", "Situação", "Multa e juros hoje"),
        [
            (
                _month(s.darf.period),
                f"{s.darf.due_date:%d/%m/%Y}",
                s.darf.amount,
                s.paid,
                STATE_LABELS[s.state],
                s.late.fine + s.late.interest if s.late else "",
            )
            for s in darfs
        ],
    )
    return f'{table}<p class="note">Multa e juros para pagamento em {today:%d/%m/%Y}.</p>'


def _months(panel: YearPanel) -> str:
    rows: list[tuple[Cell, ...]] = [
        (
            _month(m.month),
            *(m.results[key] for key in GROUP_LABELS),
            m.exempt,
            m.stock_sales,
            sum(m.losses.values(), Decimal(0)),
            sum(m.income.values(), Decimal(0)),
        )
        for m in panel.months
    ]
    return _table(
        (
            "Mês",
            *GROUP_LABELS.values(),
            "Lucro isento",
            "Vendas de ações",
            "Prejuízo a compensar",
            "Proventos",
        ),
        rows,
    )


def _entries(entries: Sequence[GuideEntry]) -> str:
    rows = []
    for entry in entries:
        values = "; ".join(
            f"{v.label}: {'não calculado' if v.amount is None else brl(v.amount)}"
            for v in entry.values
        )
        notes = " ".join((entry.description, *entry.notes)).strip()
        rows.append((entry.title, entry.where, values, notes))
    return _table(("Item", "Onde informar", "Valores", "Descrição e observações"), rows)


def report_page(overview: Overview, view: YearView) -> str:
    return (
        '<!doctype html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
        f"<title>Imposto de renda da bolsa: {view.report.year}</title>"
        f"<style>{_STYLE}</style></head><body>\n{report_body(overview, view)}\n</body></html>\n"
    )
