"""The year of investments abroad in simple Portuguese, with the fields of the return."""

from __future__ import annotations

from typing import Any

from b3_ir.domain.foreign import OUT_OF_SCOPE, ForeignAsset, ForeignKind, ForeignYear
from b3_ir.report.json_out import to_jsonable
from b3_ir.report.text import _quantity, brl

# Read on 2026-12-26 in Receita's manual for the 2026 return ("Meu Imposto de Renda").
MANUAL = (
    "https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/"
    "manual-mir/patrimonio/eventos-do-patrimonio"
)
INCOME_PATH = "Patrimônio > o bem > Eventos > Adicionar Rendimento"
INCOME_FIELD = "Aplicações Financeiras da Lei nº 14.754/2023"
LOSS_FIELD = "Possui perdas a compensar de acordo com a Lei nº 14.754, de 2023 (art. 9º)?"
TYPE_NOTE = (
    'Tipo do bem: ações vão em "Ações (inclusive as listadas em Bolsa)". Para ETF e REIT, o '
    "manual da Receita não diz qual tipo usar."
)


def foreign_json(result: ForeignYear) -> dict[str, Any]:
    """The whole result, plus the texts that the page shows with it."""
    return {
        **to_jsonable(result),
        "campo_perdas": LOSS_FIELD,
        "notas": [TYPE_NOTE, f"Atenção: {OUT_OF_SCOPE}."],
    }


def filing_fields(asset: ForeignAsset, year: int) -> dict[str, str]:
    """Name of each field of the return -> value in reais, for one asset."""
    fields = {
        f"Situação em 31/12/{year - 1}": brl(asset.previous_cost),
        f"Situação em 31/12/{year}": brl(asset.cost),
    }
    if asset.result or asset.foreign_tax:
        fields["Rendimento ou Perda"] = brl(asset.result)
        fields["Imposto Pago Exterior"] = brl(asset.foreign_tax_credit)
    return fields


def _asset(asset: ForeignAsset, year: int) -> list[str]:
    lines = [f"  {asset.asset}: {_quantity(asset.quantity)} em 31/12/{year}"]
    if asset.income:
        lines.append(f"    dividendos e juros: {brl(asset.income)}")
    if asset.gain:
        lines.append(f"    {'lucro' if asset.gain > 0 else 'perda'} nas vendas: {brl(asset.gain)}")
    if asset.foreign_tax:
        lines.append(f"    imposto pago no exterior: {brl(asset.foreign_tax)}")
    lines += [f"    [{name}] {value}" for name, value in filing_fields(asset, year).items()]
    return lines


def foreign_report_text(result: ForeignYear) -> str:
    year = result.year
    rows = [
        ("Resultado do ano", result.result),
        ("Perdas de anos anteriores usadas", -result.loss_used),
        ("Valor tributado", result.base),
        ("Imposto de 15%", result.tax),
        ("Imposto pago no exterior abatido", -result.foreign_tax_credit),
        ("Imposto na declaração", result.tax_due),
        (f"Perda que sobra para {year + 1}", result.loss_to_carry),
    ]
    width = max(len(label) for label, _ in rows)
    lines = [f"Investimentos no exterior, {year} (declaração de {year + 1})", ""]
    lines += [f"{label:<{width}}  {brl(value):>18}" for label, value in rows]
    lines += [
        "",
        "Este imposto é pago uma vez por ano, com a declaração: não há DARF mensal nem isenção "
        "por valor de venda.",
        "",
        f"Bens (campos da declaração entre colchetes; rendimento em {INCOME_PATH} > "
        f"{INCOME_FIELD})",
    ]
    for asset in result.assets:
        lines += _asset(asset, year)
    if not result.assets:
        lines.append("  nenhum")
    if result.prior_loss:
        lines += ["", f"[{LOSS_FIELD}] {brl(result.prior_loss)}"]
    lines += ["", TYPE_NOTE, "", "Como cada linha virou reais"]
    for item in result.entries:
        line = (
            f"  {item.date:%d/%m/%Y} {item.kind.value} {item.asset}: {item.currency} "
            f"{f'{item.amount.normalize():f}'.replace('.', ',')} x "
            f"{f'{item.rate:f}'.replace('.', ',')} = {brl(item.amount_brl)}"
        )
        if item.kind is ForeignKind.SELL:
            line += f" - custo {brl(item.cost_brl)} = {brl(item.result_brl)}"
        lines.append(line)
    return "\n".join([*lines, "", f"Atenção: {OUT_OF_SCOPE}."])
