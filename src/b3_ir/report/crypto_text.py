"""Text and JSON of the crypto calculation."""

from __future__ import annotations

from typing import Any

from b3_ir.domain.crypto import CryptoMonth, CryptoSale, CryptoYear, quantity_text
from b3_ir.report.json_out import to_jsonable
from b3_ir.report.text import brl


def crypto_json(result: CryptoYear) -> dict[str, Any]:
    """The whole result, plus the two flags that are computed from it."""
    data: dict[str, Any] = to_jsonable(result)
    return {**data, "incomplete": result.incomplete, "unverified": result.unverified}


def _sale(sale: CryptoSale) -> str:
    what = f"troca por {sale.swapped_for}" if sale.swapped_for else "venda"
    label = "prejuízo" if sale.gain < 0 else "ganho"
    return (
        f"  {sale.date:%d/%m} {what} de {quantity_text(sale.quantity)} {sale.asset}: "
        f"{brl(sale.value)}, custo {brl(sale.cost)}, {label} {brl(abs(sale.gain))}"
    )


def _month(month: CryptoMonth) -> list[str]:
    lines = [f"== {month.month} ==", *map(_sale, month.sales)]
    lines.append(f"  Total de vendas: {brl(month.sales_total)}")
    if month.exempt:
        lines.append(f"  Ganho isento: {brl(month.exempt)}")
    if month.taxable:
        lines.append(f"  Ganho tributado: {brl(month.taxable)}")
    if month.darf:
        lines.append(
            f"  DARF {month.darf.code}: {brl(month.darf.amount)} "
            f"(período {month.darf.period}, vence {month.darf.due_date:%d/%m/%Y})"
        )
    lines += [f"  aviso: {warning}" for warning in month.warnings]
    return lines


def crypto_report(result: CryptoYear) -> str:
    blocks = ["\n".join(_month(month)) for month in result.months]
    if not blocks:
        blocks.append(f"Nenhuma venda de criptoativo no Brasil em {result.year}.")
    if result.holdings:
        when = f"em 31/12/{result.year}" if result.finished else f"em {result.year}, até agora"
        lines = [f"== Saldo {when} (grupo {result.holdings[0].group} da declaração) =="]
        for held in result.holdings:
            code = f"código {held.code}" if held.code else "código 02, 10 ou 99: confira"
            note = "" if held.in_return else "; custo abaixo do mínimo para declarar"
            lines.append(
                f"  {held.asset}: {quantity_text(held.quantity)}, custo {brl(held.total_cost)} "
                f"({code}{note})"
            )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
