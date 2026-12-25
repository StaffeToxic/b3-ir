"""`b3-ir imposto-minimo`: estimate of the minimum tax on high incomes (IRPFM)."""

from __future__ import annotations

import argparse
from decimal import Decimal
from typing import TYPE_CHECKING

from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.minimum_tax import (
    MinimumTax,
    OtherAmounts,
    exchange_income,
    minimum_tax,
    verdict,
)
from b3_ir.inputs import load_inputs
from b3_ir.money import ZERO, parse_number
from b3_ir.report import json_out
from b3_ir.report.text import brl

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def _amount(text: str) -> Decimal:
    try:
        return parse_number(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def register(sub: Subparsers) -> None:
    parser = sub.add_parser(
        "imposto-minimo", help="estima o imposto mínimo de quem recebe mais de R$ 600 mil no ano"
    )
    parser.add_argument("entradas", nargs="+", metavar="ENTRADAS")
    parser.add_argument("--ano", type=int, required=True)
    for name, text in (
        ("--outros-rendimentos", "o que você recebeu no ano fora destes arquivos"),
        ("--imposto-ajuste", "imposto devido na declaração anual, antes das retenções"),
        ("--outros-impostos", "imposto exclusivo ou definitivo sobre os outros rendimentos"),
        ("--dividendos-fora", "dividendos de lucros até 2025, aprovados até 31/12/2025"),
    ):
        parser.add_argument(name, type=_amount, default=ZERO, metavar="VALOR", help=text)
    parser.add_argument(
        "--irrf-dividendos",
        type=_amount,
        metavar="VALOR",
        help="retenção de 10%% sobre dividendos, do informe (padrão: estimada)",
    )
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_minimo)


def _text(result: MinimumTax) -> str:
    income, other = result.exchange, result.other
    rows = [
        ("Ganhos na bolsa, já com prejuízos", income.net_gains),
        ("Lucro isento com ações", income.exempt_gains),
        ("Dividendos", income.dividends - other.excluded_dividends),
        ("JCP", income.jcp),
        ("Outros rendimentos informados", other.income),
        ("Renda na conta do ano", result.base),
        (f"Imposto mínimo ({percent(result.rate)})", result.gross_tax),
        ("Imposto já pago ou devido", result.tax_paid),
        ("Imposto mínimo a somar", result.tax_due),
        ("Retido sobre dividendos", result.dividend_withholding),
        ("Efeito na declaração", result.balance),
    ]
    width = max(len(label) for label, _ in rows)
    lines = [f"Imposto mínimo de altas rendas, {result.year} (estimativa)", ""]
    lines += [f"{label:<{width}}  {brl(value):>18}" for label, value in rows]
    lines += ["", verdict(result)]
    return "\n".join(lines)


def percent(rate: Decimal) -> str:
    return f"{rate * 100:.2f}%".replace(".", ",")


def cmd_minimo(args: argparse.Namespace) -> int:
    # Imported here because cli imports this package.
    from b3_ir.cli import EXIT_INCOMPLETE, _print_notes

    inputs = load_inputs(args.entradas)
    ledger = build_ledger(inputs.classified(), inputs.events)
    inputs.warnings.extend(ledger.warnings)
    result = minimum_tax(
        exchange_income(ledger.realized, inputs.income, args.ano, inputs.prior_losses),
        OtherAmounts(
            args.outros_rendimentos,
            args.imposto_ajuste,
            args.outros_impostos,
            args.dividendos_fora,
            args.irrf_dividendos,
        ),
        args.ano,
    )
    inputs.warnings.extend(result.warnings)
    if args.formato == "json":
        print(
            json_out.dumps(
                {
                    "imposto_minimo": result,
                    "conclusao": verdict(result),
                    "incompleto": bool(inputs.unsupported),
                    "avisos": inputs.warnings,
                    "nao_suportados": inputs.unsupported,
                    "ignorados": inputs.ignored,
                }
            )
        )
    else:
        print(_text(result))
    _print_notes(inputs)
    return EXIT_INCOMPLETE  # always an estimate: the law leaves points open
