"""A zip with everything an accountant needs to check one year."""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections.abc import Container, Iterable, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

from b3_ir.domain.explain import explain
from b3_ir.domain.future_entries import FutureEntry
from b3_ir.overview import Overview, YearView
from b3_ir.report import csv_out
from b3_ir.report.explain_text import explanation_report
from b3_ir.report.html_report import (
    LEVEL_LABELS,
    NOTICE,
    STATE_LABELS,
    STEP_TITLES,
    report_page,
)
from b3_ir.report.text import NOTHING_COMPUTED

_CONTENTS = {
    "relatorio.html": "resumo do ano, pronto para imprimir ou salvar em PDF",
    "conferencia.csv": "o que falta resolver ou conferir",
    "guia_declaracao.csv": "cada valor da declaração e onde informar",
    "bens_e_direitos.csv": "posição e custo em 31/12",
    "renda_variavel.csv": "apuração mensal",
    "rendimentos_isentos.csv": "totais isentos",
    "tributacao_exclusiva.csv": "totais de tributação exclusiva",
    "negocios.csv": "todos os negócios lidos, com o arquivo de origem",
    "vendas.csv": "custo e resultado de cada venda do ano",
    "eventos.csv": "desdobramentos, bonificações, saldos iniciais e outros eventos",
    "proventos.csv": "proventos recebidos no ano",
    "futuros.csv": "ajustes de contratos futuros informados",
    "darfs.csv": "DARFs do ano, com pagamentos",
    "calculo_mensal.txt": "o cálculo de cada mês, passo a passo, com a fonte legal",
}


def build_package(overview: Overview, year: int) -> bytes:
    view = overview.year(year)
    buffer = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        folder = Path(tmp)
        csv_out.write_annual_csv(view.report, folder)
        _write_tables(overview, view, folder)
        (folder / "relatorio.html").write_text(report_page(overview, view), encoding="utf-8")
        (folder / "calculo_mensal.txt").write_text(
            _explanations(overview, view), encoding="utf-8-sig"
        )
        written = {path.name for path in folder.iterdir()}
        (folder / "LEIA-ME.txt").write_text(_readme(overview, year, written), encoding="utf-8-sig")
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(folder.iterdir()):
                archive.write(path, f"b3-ir_{year}/{path.name}")
    return buffer.getvalue()


def _readme(overview: Overview, year: int, written: Container[str]) -> str:
    lines = [
        f"Imposto de renda da bolsa: ano-calendário {year}",
        f"Gerado pelo b3-ir em {overview.today:%d/%m/%Y}.",
        "",
        *(f"{name}: {text}" for name, text in _CONTENTS.items() if name in written),
        "",
        NOTICE,
    ]
    return "\n".join(lines) + "\n"


def _explanations(overview: Overview, view: YearView) -> str:
    year = view.report.year
    texts = [
        explanation_report(
            explain(
                overview.ledger.realized,
                year,
                int(month.month[-2:]),
                overview.inputs.prior_losses,
            )
        )
        for month in view.report.monthly_table
    ]
    if not texts:
        return (
            f"{NOTHING_COMPUTED if overview.inputs.unsupported else f'Nenhuma venda em {year}.'}\n"
        )
    return "\n\n".join(texts) + "\n"


Cell = str | Decimal | date | None


def _text(cell: Cell) -> str:
    if cell is None:
        return ""
    if isinstance(cell, Decimal):
        return csv_out._brl(cell)
    if isinstance(cell, date):
        return f"{cell:%d/%m/%Y}"
    return cell


def _write(path: Path, header: str, rows: Iterable[Sequence[Cell]]) -> None:
    csv_out._write(path, header.split(";"), [[_text(cell) for cell in row] for row in rows])


def _write_tables(overview: Overview, view: YearView, folder: Path) -> None:
    year, inputs = view.report.year, overview.inputs
    _write(
        folder / "conferencia.csv",
        "situacao;item;detalhe",
        [
            (LEVEL_LABELS[check.level], check.title, detail)
            for check in view.checks
            for detail in (check.details or ("",))
        ],
    )
    _write(
        folder / "guia_declaracao.csv",
        "etapa;item;onde_informar;campo;valor;descricao;observacoes",
        [
            (
                STEP_TITLES[entry.step],
                entry.title,
                " > ".join(entry.path),
                value.label,
                value.amount,
                entry.description,
                " ".join(entry.notes),
            )
            for entry in view.guide.entries
            for value in entry.values
        ],
    )
    # Trades of earlier years stay: they make the average cost.
    _write(
        folder / "negocios.csv",
        "data;tipo;modalidade;ticker;quantidade;preco;custos;irrf;corretora;origem",
        [
            (
                op.trade_date,
                op.side.value,
                op.trade_type.value if op.trade_type else "",
                op.ticker,
                csv_out._qty(op.quantity),
                csv_out._qty(op.unit_price),
                op.costs,
                op.irrf,
                op.broker or "",
                op.source,
            )
            for op in sorted(overview.operations, key=lambda o: (o.trade_date, o.ticker))
            if op.trade_date.year <= year
        ],
    )
    _write(
        folder / "vendas.csv",
        "data;ticker;classe;modalidade;valor_venda;custo;resultado;irrf",
        [
            (
                r.date,
                r.ticker,
                r.asset_class.value,
                r.trade_type.value,
                r.sale_value,
                r.sale_value - r.result,
                r.result,
                r.irrf,
            )
            for r in overview.ledger.realized
            if r.date.year == year
        ],
    )
    _write(
        folder / "eventos.csv",
        "data;evento;ticker;origem",
        [
            (event.date, _event_name(event), event.ticker, event.source)
            for event in inputs.events
            if event.date.year <= year and not isinstance(event, FutureEntry)
        ],
    )
    # Rows of earlier years stay: a position may have been opened then.
    if futures := [e for e in inputs.events if isinstance(e, FutureEntry) and e.date.year <= year]:
        _write(
            folder / "futuros.csv",
            "data;tipo;contrato;ajuste;custos;irrf;corretora;origem",
            [
                (
                    e.date,
                    e.kind.value,
                    e.ticker,
                    e.amount,
                    e.costs,
                    e.irrf,
                    e.broker or "",
                    e.source,
                )
                for e in sorted(futures, key=lambda e: e.date)
            ],
        )
    _write(
        folder / "proventos.csv",
        "data;ticker;tipo;valor;irrf;origem",
        [
            (i.payment_date, i.ticker, i.kind.value, i.gross, i.withheld, i.source)
            for i in inputs.income
            if i.payment_date.year == year
        ],
    )
    _write(
        folder / "darfs.csv",
        "mes;codigo;vencimento;valor;pago;falta;situacao;datas_pagamento;multa_juros_pagos",
        [
            (
                s.darf.period,
                s.darf.code,
                s.darf.due_date,
                s.darf.amount,
                s.paid,
                s.remaining,
                STATE_LABELS[s.state],
                ", ".join(f"{p.date:%d/%m/%Y}" for p in s.payments),
                sum((p.additions for p in s.payments), Decimal(0)),
            )
            for s in overview.darfs
            if s.darf.period.startswith(f"{year:04d}-")
        ],
    )


def _event_name(event: object) -> str:
    kind = getattr(event, "kind", None)
    names = {
        "OpeningPosition": "saldo_inicial",
        "TickerChange": "troca_ticker",
        "CapitalReturn": "restituicao_capital",
    }
    return str(kind) if kind is not None else names[type(event).__name__]
