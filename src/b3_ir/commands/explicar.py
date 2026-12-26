"""`b3-ir explicar`: how the tax of one month was computed."""

from __future__ import annotations

import argparse
import re
from datetime import date
from typing import TYPE_CHECKING

from b3_ir.domain.explain import explain
from b3_ir.domain.ledger import build_ledger
from b3_ir.errors import B3IRError
from b3_ir.inputs import load_inputs
from b3_ir.report import explain_text, json_out

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    parser = sub.add_parser("explicar", help="mostra, passo a passo, o cálculo de um mês")
    parser.add_argument("mes", metavar="AAAA-MM")
    parser.add_argument("entradas", nargs="+", metavar="ENTRADAS")
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_explicar)


def _month(text: str) -> tuple[int, int]:
    if re.fullmatch(r"\d{4}-\d{2}", text):
        try:
            first = date.fromisoformat(f"{text}-01")
        except ValueError:
            pass
        else:
            return first.year, first.month
    raise B3IRError(f"mês inválido: {text!r}; use AAAA-MM, por exemplo 2026-05")


def cmd_explicar(args: argparse.Namespace) -> int:
    # Imported here because cli imports this package.
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK, _print_notes

    year, month = _month(args.mes)
    inputs = load_inputs(args.entradas)
    ledger = build_ledger(inputs.classified(), inputs.events)
    explanation = explain(ledger.realized, year, month, inputs.prior_losses)
    inputs.warnings.extend(ledger.warnings)
    if args.formato == "json":
        print(
            json_out.dumps(
                {
                    "mes": explanation.month,
                    "explicacao": explanation,
                    "avisos": inputs.warnings,
                    "ignorados": inputs.ignored,
                }
            )
        )
    else:
        print(explain_text.explanation_report(explanation, bool(inputs.unsupported)))
    _print_notes(inputs)
    return EXIT_INCOMPLETE if inputs.unsupported or explanation.unverified else EXIT_OK
