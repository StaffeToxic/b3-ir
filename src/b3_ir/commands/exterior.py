"""`b3-ir exterior`: yearly tax on investments abroad (Lei 14.754/2023)."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import TYPE_CHECKING

from b3_ir.domain.foreign import OUT_OF_SCOPE
from b3_ir.foreign import foreign_report
from b3_ir.report import json_out
from b3_ir.report.foreign_text import LOSS_FIELD, filing_fields, foreign_report_text
from b3_ir.rules import UNVERIFIED

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    parser = sub.add_parser(
        "exterior", help="imposto do ano sobre ações, ETFs e outros investimentos no exterior"
    )
    parser.add_argument("entradas", nargs="+", metavar="ARQUIVO")
    parser.add_argument("--ano", type=int, required=True)
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_exterior)


def cmd_exterior(args: argparse.Namespace) -> int:
    # Imported here because cli imports this package.
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK

    result = foreign_report(args.entradas, args.ano, datetime.now().astimezone().date())
    if args.formato == "json":
        print(
            json_out.dumps(
                {
                    "exterior": result,
                    "campos": {item.asset: filing_fields(item, args.ano) for item in result.assets},
                    "campo_perdas": LOSS_FIELD,
                    "fora_da_conta": OUT_OF_SCOPE,
                }
            )
        )
    else:
        print(foreign_report_text(result))
    for warning in result.warnings:
        print(f"aviso: {warning}", file=sys.stderr)
    unverified = any(warning.startswith(UNVERIFIED) for warning in result.warnings)
    return EXIT_INCOMPLETE if unverified else EXIT_OK
