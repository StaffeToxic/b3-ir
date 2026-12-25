"""`b3-ir darf`: fine and interest of a DARF paid late."""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

from b3_ir import rules
from b3_ir.domain.assessment import due_date
from b3_ir.domain.late_payment import LatePayment, late_payment
from b3_ir.money import CENT, ZERO, parse_brl, to_decimal
from b3_ir.report import json_out
from b3_ir.report.text import brl
from b3_ir.selic import load_selic

if TYPE_CHECKING:
    from b3_ir.commands import Subparsers

EXIT_OK = 0
EXIT_INCOMPLETE = 3

SICALC_URL = "https://sicalc.receita.fazenda.gov.br/"
CONFIRM = f"Confirme os valores e emita o DARF no Sicalc, da Receita Federal: {SICALC_URL}"


def _amount(text: str) -> Decimal:
    try:
        value = parse_brl(text) if "," in text else to_decimal(text.strip())
        exact_cents = value == value.quantize(CENT)
    except (ValueError, InvalidOperation):
        raise argparse.ArgumentTypeError(f"valor inválido: {text!r}") from None
    # Three decimals usually means "1.000" typed as a thousand, which would be read as 1.
    if not exact_cents or value.as_tuple().exponent not in (0, -1, -2):
        raise argparse.ArgumentTypeError(
            f"valor inválido: {text!r}; escreva 1000, 1000.00 ou 1.000,00"
        )
    if value <= ZERO:
        raise argparse.ArgumentTypeError("o valor deve ser maior que zero")
    return value.quantize(CENT)


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"data inválida: {text!r}; use AAAA-MM-DD") from None


def _due_date_of_period(text: str) -> date:
    try:
        first = date.fromisoformat(f"{text}-01")
    except ValueError:
        raise argparse.ArgumentTypeError(f"período inválido: {text!r}; use AAAA-MM") from None
    return due_date(first.year, first.month)


def _percent(rate: Decimal) -> str:
    return f"{rate * 100:.2f}%".replace(".", ",")


def _text(result: LatePayment, code: str, due: date, payment: date) -> str:
    lines = [
        f"DARF código {code}",
        f"Vencimento: {due:%d/%m/%Y}",
        f"Pagamento:  {payment:%d/%m/%Y} ({result.days_late} dia(s) de atraso)",
        "",
        f"Principal:  {brl(result.principal)}",
        f"Multa:      {brl(result.fine)} ({_percent(result.fine_rate)})",
        f"Juros:      {brl(result.interest)} ({_percent(result.interest_rate)})",
        f"Total:      {brl(result.total)}",
    ]
    if result.days_late == 0:
        lines.append("\nPagamento no prazo: sem multa nem juros.")
    lines += [f"\naviso: {warning}" for warning in result.warnings]
    lines.append(f"\n{CONFIRM}")
    return "\n".join(lines)


def cmd_darf(args: argparse.Namespace) -> int:
    due: date = args.vencimento
    payment: date = args.pagamento
    result = late_payment(args.valor, due, payment, load_selic())
    code = str(rules.get("darf_code_variable_income", due).value)
    if args.formato == "json":
        print(
            json_out.dumps(
                {
                    "codigo_receita": code,
                    "vencimento": due,
                    "pagamento": payment,
                    "acrescimos": result,
                    "avisos": [*result.warnings, CONFIRM],
                }
            )
        )
    else:
        print(_text(result, code, due, payment))
    return EXIT_INCOMPLETE if result.warnings else EXIT_OK


def register(sub: Subparsers) -> None:
    parser = sub.add_parser("darf", help="multa e juros de um DARF pago em atraso")
    parser.add_argument("--valor", type=_amount, required=True, help="imposto devido, ex.: 91,81")
    due = parser.add_mutually_exclusive_group(required=True)
    due.add_argument(
        "--vencimento", type=_day, metavar="AAAA-MM-DD", help="data de vencimento do DARF"
    )
    due.add_argument(
        "--periodo",
        type=_due_date_of_period,
        dest="vencimento",
        metavar="AAAA-MM",
        help="mês da apuração; o vencimento é calculado",
    )
    parser.add_argument(
        "--pagamento", type=_day, required=True, metavar="AAAA-MM-DD", help="data do pagamento"
    )
    parser.add_argument("--formato", choices=["texto", "json"], default="texto")
    parser.set_defaults(handler=cmd_darf)
