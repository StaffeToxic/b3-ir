"""`b3-ir cripto`: tax on crypto assets kept in Brazil (specs/012-crypto-assets)."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from b3_ir.crypto import load_crypto_year
from b3_ir.errors import B3IRError
from b3_ir.report import json_out
from b3_ir.report.crypto_text import crypto_json, crypto_report

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    parser = sub.add_parser("cripto", help="imposto sobre criptoativos mantidos no Brasil")
    parser.add_argument("arquivo", metavar="ARQUIVO.csv")
    parser.add_argument("--ano", type=int, required=True)
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_cripto)


def cmd_cripto(args: argparse.Namespace) -> int:
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK

    path = Path(args.arquivo)
    if not path.is_file():
        raise B3IRError(f"arquivo não encontrado: {path}")
    result = load_crypto_year(path, args.ano, datetime.now().astimezone().date())
    if args.formato == "json":
        print(json_out.dumps(crypto_json(result)))
    else:
        print(crypto_report(result))
    for item in result.set_apart:
        print(f"não suportado: {item}", file=sys.stderr)
    for warning in result.warnings:
        print(f"aviso: {warning}", file=sys.stderr)
    return EXIT_INCOMPLETE if result.incomplete or result.unverified else EXIT_OK
