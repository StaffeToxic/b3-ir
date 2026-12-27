"""`b3-ir declaracao`, `conferir` and `pacote`: from the numbers to the annual return."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Collection, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from b3_ir.domain.checklist import CheckItem, CheckLevel
from b3_ir.domain.filing_guide import FilingGuide
from b3_ir.errors import B3IRError
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.own_files import load_overview
from b3_ir.report import json_out
from b3_ir.report.html_report import LEVEL_LABELS, STEP_TITLES
from b3_ir.report.package import build_package
from b3_ir.report.text import brl

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    guide = sub.add_parser("declaracao", help="cada valor da declaração e onde informar")
    guide.set_defaults(handler=cmd_declaracao)
    check = sub.add_parser("conferir", help="o que resolver antes de declarar")
    check.set_defaults(handler=cmd_conferir)
    package = sub.add_parser("pacote", help="zip com planilhas e relatório para o contador")
    package.set_defaults(handler=cmd_pacote)
    for parser in (guide, check, package):
        parser.add_argument("entradas", nargs="+", metavar="ENTRADAS")
        parser.add_argument("--ano", type=int, required=True, help="ano-calendário")
    for parser in (guide, check):
        parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    package.add_argument("--saida", required=True, metavar="ARQUIVO.zip")


def _check_year(year: int, years: Collection[int], refused: Sequence[str] = ()) -> None:
    if year not in years:
        known = ", ".join(map(str, sorted(years))) or "nenhum"
        raise B3IRError("; ".join([f"não há dados de {year}; anos encontrados: {known}", *refused]))


def _overview(args: argparse.Namespace) -> Overview:
    overview = Overview.build(load_inputs(args.entradas), datetime.now().astimezone().date())
    _check_year(args.ano, overview.years)
    return overview


def _exit_code(checks: list[CheckItem]) -> int:
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK

    pending = any(check.level is CheckLevel.ERROR for check in checks)
    return EXIT_INCOMPLETE if pending else EXIT_OK


def guide_text(guide: FilingGuide) -> str:
    lines = [f"== Declaração {guide.exercise} (ano-calendário {guide.year}) =="]
    if guide.notice:
        lines.append(guide.notice)
    for step, title in STEP_TITLES.items():
        lines += ["", title.upper()]
        entries = [entry for entry in guide.entries if entry.step is step]
        if not entries:
            lines.append("  nada a declarar aqui")
        for entry in entries:
            lines += ["", f"  {entry.title}", f"    Onde: {entry.where}"]
            for value in entry.values:
                amount = "não informado" if value.amount is None else brl(value.amount)
                lines.append(f"    {value.label}: {amount}")
            if entry.description:
                lines.append(f"    Descrição: {entry.description}")
            lines += [f"    ! {note}" for note in entry.notes]
    return "\n".join(lines)


def checks_text(checks: list[CheckItem]) -> str:
    lines = []
    for check in checks:
        lines.append(f"[{LEVEL_LABELS[check.level]}] {check.title}")
        lines += [f"    {detail}" for detail in check.details]
    return "\n".join(lines)


def cmd_declaracao(args: argparse.Namespace) -> int:
    view = _overview(args).year(args.ano)
    if args.formato == "json":
        print(json_out.dumps({"guia": view.guide, "conferencia": view.checks}))
    else:
        print(guide_text(view.guide))
        problems = [check for check in view.checks if check.level is CheckLevel.ERROR]
        if problems:
            print("\nANTES DE DECLARAR\n" + checks_text(problems))
    return _exit_code(view.checks)


def cmd_conferir(args: argparse.Namespace) -> int:
    checks = _overview(args).year(args.ano).checks
    print(
        json_out.dumps({"conferencia": checks}) if args.formato == "json" else checks_text(checks)
    )
    return _exit_code(checks)


def cmd_pacote(args: argparse.Namespace) -> int:
    overview, own = load_overview(args.entradas, datetime.now().astimezone().date())
    _check_year(args.ano, {*overview.years, *own.years}, own.unsupported)
    target = Path(args.saida)
    if target.exists():
        raise B3IRError(f"o arquivo já existe: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(build_package(overview, args.ano, own))
    print(target)
    for item in own.unsupported:
        print(f"não suportado: {item}", file=sys.stderr)
    return _exit_code(overview.year(args.ano).checks)
