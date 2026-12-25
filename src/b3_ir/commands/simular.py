"""`b3-ir simular`: tax effect of a sale before making it."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

from b3_ir.catalog import load_catalog
from b3_ir.domain.classify import asset_class_of
from b3_ir.domain.simulate import HypotheticalSale, simulate
from b3_ir.errors import B3IRError
from b3_ir.inputs import load_inputs
from b3_ir.money import parse_brl, to_decimal
from b3_ir.report import explain_text, json_out

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers


def register(sub: Subparsers) -> None:
    parser = sub.add_parser("simular", help="estima o imposto de uma venda antes de fazê-la")
    parser.add_argument("entradas", nargs="+", metavar="ENTRADAS")
    parser.add_argument(
        "--vender",
        action="append",
        required=True,
        metavar="TICKER:QUANTIDADE:PREÇO",
        help="venda hipotética, por exemplo PETR4:100:38,50 (pode repetir)",
    )
    parser.add_argument("--data", metavar="AAAA-MM-DD", help="data da venda (padrão: hoje)")
    parser.add_argument("--custos", default="0", help="total de custos das vendas simuladas")
    parser.add_argument("--irrf", default="0", help="total de IRRF das vendas simuladas")
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_simular)


def _amount(name: str, text: str) -> Decimal:
    try:
        return parse_brl(text) if "," in text else to_decimal(text.strip())
    except (InvalidOperation, ValueError):
        raise B3IRError(f"{name} inválido: {text!r}") from None


def _sale(text: str) -> HypotheticalSale:
    parts = [part.strip() for part in text.split(":")]
    if len(parts) != 3 or not parts[0]:
        raise B3IRError(f"venda inválida: {text!r}; use TICKER:QUANTIDADE:PREÇO")
    ticker, quantity, price = parts
    # Digits only: "1.000" would otherwise be read as one share.
    if not (quantity.isascii() and quantity.isdigit()):
        raise B3IRError(f"quantidade inválida: {quantity!r}; use só algarismos, como 1000")
    try:
        return HypotheticalSale(ticker.upper(), Decimal(quantity), _amount("preço", price))
    except ValueError as exc:
        raise B3IRError(f"venda inválida: {text!r} ({exc})") from None


def _day(text: str | None) -> date:
    if text is None:
        return datetime.now().astimezone().date()
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise B3IRError(f"data inválida: {text!r}; use AAAA-MM-DD") from None


def cmd_simular(args: argparse.Namespace) -> int:
    # Imported here because cli imports this package.
    from b3_ir.cli import EXIT_INCOMPLETE, EXIT_OK, _print_notes

    sales = [_sale(text) for text in args.vender]
    day = _day(args.data)
    costs, irrf = _amount("custo", args.custos), _amount("IRRF", args.irrf)
    catalog = load_catalog()
    for sale in sales:
        # Gives the reason for a refused asset, which load_inputs drops from the position.
        asset_class_of(sale.ticker, catalog.asset_classes, catalog.refused)
    inputs = load_inputs(args.entradas)
    inputs.classified()  # records the classification warnings
    simulation = simulate(
        inputs.operations,
        inputs.events,
        sales,
        day,
        costs,
        irrf,
        catalog.asset_classes,
        inputs.prior_losses,
    )
    if args.formato == "json":
        print(
            json_out.dumps(
                {
                    "simulacao": simulation,
                    "estimativa": explain_text.ESTIMATE_NOTE,
                    "avisos": inputs.warnings,
                    "ignorados": inputs.ignored,
                }
            )
        )
    else:
        print(explain_text.simulation_report(simulation))
    _print_notes(inputs)
    unverified = simulation.before.unverified or simulation.after.unverified
    return EXIT_INCOMPLETE if inputs.unsupported or unverified else EXIT_OK
