"""`b3-ir fechar` and `calendario`: files that go from one use of b3-ir to the next."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from b3_ir.errors import B3IRError
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.own_files import load_overview
from b3_ir.report.calendar import darf_calendar
from b3_ir.report.csv_out import closing_csv

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    close = sub.add_parser(
        "fechar", help="guarda carteira e prejuízos do fim do ano para usar no seguinte"
    )
    close.set_defaults(handler=cmd_fechar)
    close.add_argument("--ano", type=int, required=True, help="ano que terminou")
    calendar = sub.add_parser(
        "calendario", help="lembretes dos DARFs a vencer, para a agenda do celular"
    )
    calendar.set_defaults(handler=cmd_calendario)
    for parser, name in ((close, "ARQUIVO.csv"), (calendar, "ARQUIVO.ics")):
        parser.add_argument("entradas", nargs="+", metavar="ENTRADAS")
        parser.add_argument("--saida", required=True, metavar=name)


def _overview(args: argparse.Namespace) -> Overview:
    return Overview.build(load_inputs(args.entradas), datetime.now().astimezone().date())


def _write(target: Path, content: str) -> None:
    if target.exists():
        raise B3IRError(f"o arquivo já existe: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content.encode())
    print(target)


def _exit_code(overview: Overview) -> int:
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK

    for item in overview.inputs.unsupported:
        print(f"não suportado: {item}", file=sys.stderr)
    return EXIT_INCOMPLETE if overview.inputs.unsupported else EXIT_OK


def cmd_fechar(args: argparse.Namespace) -> int:
    overview = _overview(args)
    closing = overview.closing(args.ano)
    if not closing.rows:
        raise B3IRError(f"não há carteira nem prejuízo no fim de {args.ano} para guardar")
    _write(Path(args.saida), closing_csv(closing))
    for warning in closing.warnings:
        print(f"aviso: {warning}", file=sys.stderr)
    return _exit_code(overview)


def cmd_calendario(args: argparse.Namespace) -> int:
    overview, own = load_overview(args.entradas, datetime.now().astimezone().date())
    content = darf_calendar(overview.darfs, overview.today, own.crypto_months)
    if not content:
        print("Nenhum DARF a vencer.")
        return _exit_code(overview)
    _write(Path(args.saida), content)
    return _exit_code(overview)
