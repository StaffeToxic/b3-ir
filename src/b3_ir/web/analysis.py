"""What the page asks for, computed from the uploaded files.

Nothing is kept from one call to the next: each one receives the files again, writes them to a
temporary folder and deletes it before computing.
"""

from __future__ import annotations

import re
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any

from b3_ir.catalog import load_catalog
from b3_ir.domain.explain import explain
from b3_ir.domain.minimum_tax import OtherAmounts, exchange_income, minimum_tax, verdict
from b3_ir.domain.simulate import HypotheticalSale, simulate
from b3_ir.errors import B3IRError, UnsupportedOperationError
from b3_ir.inputs import Inputs, load_inputs
from b3_ir.money import ZERO, parse_number
from b3_ir.overview import Overview
from b3_ir.own_files import OwnResults, own_file, own_results
from b3_ir.report.calendar import darf_calendar
from b3_ir.report.crypto_text import crypto_json
from b3_ir.report.csv_out import closing_csv
from b3_ir.report.explain_text import explanation_report
from b3_ir.report.foreign_text import foreign_json
from b3_ir.report.html_report import report_body
from b3_ir.report.json_out import to_jsonable
from b3_ir.report.package import build_package

ROOT_FOLDER = "upload"
MAX_SCENARIOS = 2
_SAFE = re.compile(r"[^\w.\- ]", re.UNICODE)

Uploads = list[tuple[str, bytes]]


def safe_relative_path(name: str) -> PurePosixPath:
    """Keep at most the last three path parts, without traversal or odd characters."""
    parts = [p for p in re.split(r"[\\/]", name) if p not in {"", ".", ".."}]
    cleaned = [_SAFE.sub("_", p).strip(" .") or "_" for p in parts[-3:]]
    if not cleaned:
        raise ValueError("nome de arquivo vazio")
    if len(cleaned) == 1:
        cleaned.insert(0, ROOT_FOLDER)
    return PurePosixPath(*cleaned)


def _load(uploads: Uploads) -> Inputs:
    with tempfile.TemporaryDirectory(prefix="b3ir-") as tmp:
        root = Path(tmp)
        for name, content in uploads:
            if own_file(name, content):
                continue
            target = root / safe_relative_path(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        return load_inputs([root])


def _load_all(uploads: Uploads, today: date) -> tuple[Overview, OwnResults]:
    inputs, own = _load(uploads), own_results(uploads, today)
    inputs.unsupported.extend(own.unsupported)
    return Overview.build(inputs, today), own


def _closings(overview: Overview) -> dict[int, dict[str, Any]]:
    """The file for next year of each year that is over and leaves something."""
    closings = {}
    for year in overview.years:
        try:
            closing = overview.closing(year)
        except UnsupportedOperationError:
            continue
        if closing.rows:
            closings[year] = {"csv": closing_csv(closing), "avisos": closing.warnings}
    return closings


def analyze_files(uploads: Uploads, today: date) -> dict[str, Any]:
    """Run the full pipeline on uploaded files and return a JSON-ready result."""
    overview, own = _load_all(uploads, today)
    inputs = overview.inputs
    years = sorted({*overview.years, *own.years})
    views = {str(year): overview.year(year) for year in years}
    realized = overview.ledger.realized
    result = to_jsonable(
        {
            "hoje": today,
            "anos": years,
            "cripto": {year: crypto_json(item) for year, item in own.crypto.items()},
            "exterior": {year: foreign_json(item) for year, item in own.foreign.items()},
            "posicoes": overview.ledger.open_positions(),
            "mensal": {year: view.report.monthly_table for year, view in views.items()},
            "explicacoes": {
                month.month: explanation_report(
                    explain(realized, int(year), int(month.month[-2:]), inputs.prior_losses)
                )
                for year, view in views.items()
                for month in view.report.monthly_table
            },
            "anual": {year: view.report for year, view in views.items()},
            "painel": {year: view.panel for year, view in views.items()},
            "guia": {year: view.guide for year, view in views.items()},
            "conferencia": {year: view.checks for year, view in views.items()},
            "relatorio": {year: report_body(overview, view) for year, view in views.items()},
            "darfs": overview.darfs,
            "calendario": darf_calendar(overview.darfs, today, own.crypto_months),
            "fechamento": _closings(overview),
            "pagamentos": inputs.payments,
            "avisos": inputs.warnings,
            "nao_suportados": inputs.unsupported,
            "ignorados": inputs.ignored,
        }
    )
    assert isinstance(result, dict)
    return result


def package_files(uploads: Uploads, year: object, today: date) -> bytes:
    overview, own = _load_all(uploads, today)
    if not isinstance(year, int) or year not in {*overview.years, *own.years}:
        raise B3IRError("; ".join([f"não há dados de {year}", *own.unsupported]))
    return build_package(overview, year, own)


def _amount(label: str, value: object, default: Decimal | None = None) -> Decimal:
    if value in (None, "") and default is not None:
        return default
    if not isinstance(value, str) or not value.strip():
        raise B3IRError(f"informe {label}")
    try:
        return parse_number(value)
    except (ValueError, ArithmeticError) as exc:
        raise B3IRError(f"{label}: {exc}") from None


def minimum_tax_files(
    uploads: Uploads, year: object, amounts: object, today: date
) -> dict[str, Any]:
    if not isinstance(year, int) or not isinstance(amounts, dict):
        raise ValueError("informe 'ano' e 'valores'")
    overview = Overview.build(_load(uploads), today)
    withheld = amounts.get("irrf_dividendos")
    other = OtherAmounts(
        _amount("os outros rendimentos", amounts.get("outros_rendimentos"), ZERO),
        _amount("o imposto da declaração anual", amounts.get("imposto_ajuste"), ZERO),
        _amount("os outros impostos", amounts.get("outros_impostos"), ZERO),
        _amount("os dividendos fora da conta", amounts.get("dividendos_fora"), ZERO),
        _amount("o imposto retido sobre dividendos", withheld) if withheld else None,
    )
    inputs = overview.inputs
    exchange = exchange_income(overview.ledger.realized, inputs.income, year, inputs.prior_losses)
    result = minimum_tax(exchange, other, year)
    answer = to_jsonable({"imposto_minimo": result, "conclusao": verdict(result)})
    assert isinstance(answer, dict)
    return answer


def _sales(scenario: dict[str, Any]) -> list[HypotheticalSale]:
    rows = scenario.get("vendas")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("cenário sem a lista 'vendas'")
    sales = []
    for row in rows:
        ticker = str(row.get("ticker") or "").strip().upper()
        if not ticker:
            raise B3IRError("escolha o ativo da venda")
        try:
            sales.append(
                HypotheticalSale(
                    ticker,
                    _amount("a quantidade", row.get("quantidade")),
                    _amount("o preço", row.get("preco")),
                )
            )
        except ValueError as exc:
            raise B3IRError(f"venda de {ticker}: {exc}") from None
    return sales


def simulate_files(uploads: Uploads, scenarios: object, today: date) -> dict[str, Any]:
    """Compute each scenario on its own: an error in one does not hide the other."""
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= MAX_SCENARIOS:
        raise ValueError(f"informe de 1 a {MAX_SCENARIOS} cenários")
    if not all(isinstance(scenario, dict) for scenario in scenarios):
        raise ValueError("cenário inválido")
    inputs = _load(uploads)
    inputs.classified()
    classes = load_catalog().asset_classes
    results: list[object] = []
    for scenario in scenarios:
        try:
            try:
                day = date.fromisoformat(str(scenario.get("data") or today))
            except ValueError:
                raise B3IRError("data da venda inválida") from None
            outcome = simulate(
                inputs.operations,
                inputs.events,
                _sales(scenario),
                day,
                _amount("os custos", scenario.get("custos"), ZERO),
                _amount("o IRRF", scenario.get("irrf"), ZERO),
                classes,
                inputs.prior_losses,
            )
        except B3IRError as exc:
            results.append({"erro": str(exc)})
        else:
            results.append(outcome)
    answer = to_jsonable({"cenarios": results})
    assert isinstance(answer, dict)
    return answer
