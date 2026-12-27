"""A zip with everything an accountant needs to check one year."""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from b3_ir.domain.checklist import CheckItem, CheckLevel
from b3_ir.domain.crypto import CryptoYear
from b3_ir.domain.explain import explain
from b3_ir.domain.foreign import ForeignYear
from b3_ir.domain.future_entries import FutureEntry
from b3_ir.overview import Overview, YearView
from b3_ir.own_files import OwnResults
from b3_ir.report import csv_out
from b3_ir.report.crypto_text import crypto_report
from b3_ir.report.explain_text import explanation_report
from b3_ir.report.foreign_text import foreign_report_text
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
    "cripto.txt": "criptoativos: vendas, DARFs, saldo e avisos",
    "cripto_meses.csv": "criptoativos: apuração e DARF de cada mês com venda",
    "cripto_carteira.csv": "criptoativos: quantidade e custo para a declaração",
    "exterior.txt": "investimentos no exterior: a conta do ano, os campos da declaração e avisos",
    "exterior_linhas.csv": "investimentos no exterior: como cada linha virou reais",
    "exterior_bens.csv": "investimentos no exterior: custo e rendimento de cada bem",
}


_APART = (
    "Criptoativos e investimentos no exterior têm conta própria: os valores deles estão só nos "
    "arquivos com esses nomes."
)


def build_package(overview: Overview, year: int, own: OwnResults | None = None) -> bytes:
    own = own or OwnResults()
    crypto, foreign = own.crypto.get(year), own.foreign.get(year)
    view = overview.year(year)
    if crypto or foreign:
        order = list(CheckLevel)
        # What is fine was only looked at in the B3 operations.
        checks = [
            replace(check, title=f"{check.title} (operações na B3)")
            if check.level is CheckLevel.OK
            else check
            for check in view.checks
        ] + _own_checks(crypto, foreign, overview.today)
        view = replace(view, checks=sorted(checks, key=lambda item: order.index(item.level)))
    buffer = io.BytesIO()
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        folder = Path(tmp)
        csv_out.write_annual_csv(view.report, folder)
        _write_tables(overview, view, folder)
        (folder / "relatorio.html").write_text(report_page(overview, view), encoding="utf-8")
        (folder / "calculo_mensal.txt").write_text(
            _explanations(overview, view, "na B3 " if crypto or foreign else ""),
            encoding="utf-8-sig",
        )
        if crypto:
            _write_crypto(crypto, folder)
        if foreign:
            _write_foreign(foreign, folder)
        written = {path.name for path in folder.iterdir()}
        (folder / "LEIA-ME.txt").write_text(_readme(overview, year, written), encoding="utf-8-sig")
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(folder.iterdir()):
                archive.write(path, f"b3-ir_{year}/{path.name}")
    return buffer.getvalue()


def _readme(overview: Overview, year: int, written: set[str]) -> str:
    lines = [
        f"Imposto de renda da bolsa: ano-calendário {year}",
        f"Gerado pelo b3-ir em {overview.today:%d/%m/%Y}.",
        "",
        *(f"{name}: {text}" for name, text in _CONTENTS.items() if name in written),
        "",
        *([_APART, ""] if {"cripto.txt", "exterior.txt"} & written else []),
        NOTICE,
    ]
    return "\n".join(lines) + "\n"


def _explanations(overview: Overview, view: YearView, where: str) -> str:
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
        nothing = f"Nenhuma venda {where}em {year}."
        return f"{NOTHING_COMPUTED if overview.inputs.unsupported else nothing}\n"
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


def _own_checks(
    crypto: CryptoYear | None, foreign: ForeignYear | None, today: date
) -> list[CheckItem]:
    """What to look at in the two calculations, for the report and ``conferencia.csv``."""
    details: dict[str, list[str]] = {}
    if crypto:
        details["Criptoativos"] = [
            f"DARF {month.darf.code} de {month.month} venceu em {month.darf.due_date:%d/%m/%Y}: "
            "confira se foi pago"
            for month in crypto.months
            if month.darf and month.darf.due_date < today
        ]
        # Rows set apart are already in the list of unsupported items.
        details["Criptoativos"] += crypto.warnings
        details["Criptoativos"] += [f"{m.month}: {w}" for m in crypto.months for w in m.warnings]
    if foreign:
        details["Investimentos no exterior"] = list(foreign.warnings)
    return [
        CheckItem(CheckLevel.ATTENTION, f"{name}: para conferir", tuple(items))
        for name, items in details.items()
        if items
    ]


def _with_warnings(text: str, warnings: Sequence[str]) -> str:
    if warnings:
        text += "\n\nAvisos\n" + "\n".join(f"  ! {warning}" for warning in warnings)
    return text + "\n"


def _write_crypto(result: CryptoYear, folder: Path) -> None:
    (folder / "cripto.txt").write_text(
        _with_warnings(crypto_report(result), [*result.set_apart, *result.warnings]),
        encoding="utf-8-sig",
    )
    if result.months:
        _write(
            folder / "cripto_meses.csv",
            "mes;vendas;ganhos;prejuizos;isento;tributado;imposto;darf;codigo;vencimento;avisos",
            [
                (
                    m.month,
                    m.sales_total,
                    m.gains,
                    m.losses,
                    m.exempt,
                    m.taxable,
                    m.tax,
                    m.darf.amount if m.darf else None,
                    m.darf.code if m.darf else None,
                    m.darf.due_date if m.darf else None,
                    " | ".join(m.warnings),
                )
                for m in result.months
            ],
        )
    if result.holdings:
        _write(
            folder / "cripto_carteira.csv",
            "ativo;quantidade;custo;saldo_em;grupo;codigo;declaracao",
            [
                (
                    held.asset,
                    csv_out._qty(held.quantity),
                    held.total_cost,
                    f"31/12/{result.year}" if result.finished else "até agora",
                    held.group,
                    held.code or "02, 10 ou 99: confira",
                    "declarar" if held.in_return else "abaixo do mínimo",
                )
                for held in result.holdings
            ],
        )


def _write_foreign(result: ForeignYear, folder: Path) -> None:
    (folder / "exterior.txt").write_text(
        _with_warnings(foreign_report_text(result), result.warnings), encoding="utf-8-sig"
    )
    if result.entries:
        _write(
            folder / "exterior_linhas.csv",
            "data;tipo;ativo;moeda;valor;cotacao;valor_reais;custo_reais;resultado_reais;"
            "imposto_exterior_reais;origem",
            [
                (
                    e.date,
                    e.kind.value,
                    e.asset,
                    e.currency,
                    csv_out._qty(e.amount),
                    csv_out._qty(e.rate),
                    e.amount_brl,
                    e.cost_brl,
                    e.result_brl,
                    e.tax_brl,
                    e.source,
                )
                for e in result.entries
            ],
        )
    if result.assets:
        _write(
            folder / "exterior_bens.csv",
            f"ativo;moeda;quantidade;situacao_{result.year - 1};situacao_{result.year};"
            "dividendos_juros;resultado_vendas;resultado;imposto_exterior;imposto_abatido",
            [
                (
                    a.asset,
                    a.currency,
                    csv_out._qty(a.quantity),
                    a.previous_cost,
                    a.cost,
                    a.income,
                    a.gain,
                    a.result,
                    a.foreign_tax,
                    a.foreign_tax_credit,
                )
                for a in result.assets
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
