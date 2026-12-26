"""Portuguese text of an explained month and of a simulation, for non-accountants."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from b3_ir import rules
from b3_ir.domain.assessment import BUCKET_COMMON, BUCKET_DAY, BUCKET_FII
from b3_ir.domain.explain import (
    BucketStep,
    ExemptionStatus,
    ExemptionStep,
    MonthExplanation,
    PaymentStep,
    RuleRef,
    TradeStep,
)
from b3_ir.domain.models import AssetClass, TradeType
from b3_ir.domain.simulate import Simulation
from b3_ir.money import ZERO
from b3_ir.report.text import _CATEGORY_LABELS, NOTHING_COMPUTED, _quantity, brl

ESTIMATE_NOTE = (
    "Isto é uma estimativa, não uma recomendação de compra ou venda. Custos da corretora e "
    "IRRF são só os que você informou, e só o mês da venda é recalculado."
)

_MONTHS = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip
_BUCKET_LABELS = {
    BUCKET_COMMON: "Operações comuns",
    BUCKET_DAY: "Day trade",
    BUCKET_FII: "FIIs e Fiagros",
}


def _month_name(month: str) -> str:
    first = date.fromisoformat(f"{month}-01")
    return f"{_MONTHS[first.month - 1]} de {first.year}"


def _result(value: Decimal) -> str:
    return f"prejuízo de {brl(-value)}" if value < ZERO else f"lucro de {brl(value)}"


def _percent(rate: Decimal) -> str:
    return f"{(rate * 100).normalize():f}".replace(".", ",") + "%"


def _sources(refs: Iterable[RuleRef]) -> list[str]:
    lines = []
    for ref in dict.fromkeys(refs):
        mark = "" if ref.verified else f" [{rules.UNVERIFIED}: não confirmada em fonte oficial]"
        lines.append(f"  Fonte: {ref.source}{mark}")
    return lines


def explanation_report(explanation: MonthExplanation, incomplete: bool = False) -> str:
    name = _month_name(explanation.month)
    lines = [f"== Como o imposto de {name} foi calculado =="]
    if not explanation.trades:
        lines += ["", *_no_sales(explanation, name, incomplete)]
        return "\n".join(lines)
    futures = any(trade.asset_class is AssetClass.FUTURE for trade in explanation.trades)
    sold = "Vendas, opções e futuros encerrados" if futures else "Vendas e opções encerradas"
    lines += ["", f"1. {sold} no mês"]
    for trade in explanation.trades:
        lines += _trade(trade)
    lines.append("  O custo soma as compras e as taxas; em operações comuns, vale o preço médio.")
    lines += _sources(ref for trade in explanation.trades for ref in trade.rules)
    lines += ["", "2. Resultado por tipo de operação"]
    lines += [
        f"  {_CATEGORY_LABELS[c.category]}: {_result(c.result)}" for c in explanation.categories
    ]
    lines += ["", "3. Isenção para vendas pequenas de ações", *_exemption(explanation.exemption)]
    if futures:
        lines.append("  Contratos futuros também não têm essa isenção.")
    lines += ["", "4. Prejuízos anteriores e imposto"]
    for bucket in explanation.buckets:
        lines += _bucket(bucket)
    lines += ["", "5. Imposto já retido na fonte (IRRF)", *_irrf(explanation)]
    lines += ["", "6. Valor a pagar", *_payment(explanation.payment)]
    return "\n".join(lines)


def _no_sales(explanation: MonthExplanation, name: str, incomplete: bool) -> list[str]:
    lines = [
        NOTHING_COMPUTED
        if incomplete
        else f"Não houve vendas em {name}: nenhum imposto novo neste mês."
    ]
    lines += [
        f"  Prejuízo guardado ({_BUCKET_LABELS[b.bucket]}): {brl(b.closing_loss)}"
        for b in explanation.buckets
    ]
    if explanation.payment.carried_in:
        lines += ["", "Valor a pagar", *_payment(explanation.payment)]
    return lines


def _trade(trade: TradeStep) -> list[str]:
    if trade.unknown_cost:
        return _unknown_cost_trade(trade)
    if trade.asset_class is AssetClass.OPTION:
        return _option_trade(trade)
    if trade.asset_class is AssetClass.FUTURE:
        return _future_trade(trade)
    if trade.trade_type is TradeType.DAY:
        kind = "day trade (compra e venda no mesmo dia)"
    elif trade.exercise:
        kind = "venda por exercício de opção"
    else:
        kind = "operação comum"
    return [
        f"  {trade.date:%d/%m/%Y}  {trade.ticker}, {kind}",
        f"    vendeu por {brl(trade.sale_value)}, custo de {brl(trade.cost_basis)}: "
        f"{_result(trade.result)}",
    ]


def _unknown_cost_trade(trade: TradeStep) -> list[str]:
    return [
        f"  {trade.date:%d/%m/%Y}  {trade.ticker}, venda sem custo conhecido",
        f"    vendeu por {brl(trade.sale_value)}; o lucro ou prejuízo ficou fora do cálculo",
    ]


def _option_trade(trade: TradeStep) -> list[str]:
    kind = "opção, day trade" if trade.trade_type is TradeType.DAY else "opção"
    head = f"  {trade.date:%d/%m/%Y}  {trade.ticker}, {kind}"
    if not (trade.sale_value or trade.cost_basis):
        return [
            head,
            f"    abertura da posição, só com IRRF de {brl(trade.irrf)}; sem resultado ainda",
        ]
    return [
        head,
        f"    prêmio recebido de {brl(trade.sale_value)}, prêmio pago e taxas de "
        f"{brl(trade.cost_basis)}: {_result(trade.result)}",
    ]


def _future_trade(trade: TradeStep) -> list[str]:
    kind = "day trade" if trade.trade_type is TradeType.DAY else "posição encerrada"
    return [
        f"  {trade.date:%d/%m/%Y}  {trade.ticker}, contrato futuro, {kind}",
        f"    ajustes somados de {brl(trade.sale_value)}, taxas de {brl(trade.cost_basis)}: "
        f"{_result(trade.result)}",
    ]


def _exemption(step: ExemptionStep) -> list[str]:
    if step.status is ExemptionStatus.NO_SALES:
        lines = [
            "  Não se aplica: não houve venda comum de ações no mês.",
            "  Day trade, opções, units, direitos de subscrição, ETFs, BDRs, FIIs e Fiagros não "
            "têm essa isenção.",
        ]
    else:
        lines = [
            f"  Vendas comuns de ações no mês: {brl(step.stock_sales)} (limite: {brl(step.limit)})"
        ]
        if step.status is ExemptionStatus.APPLIED:
            lines.append(
                f"  Aplicada: as vendas não passaram do limite, então o lucro de "
                f"{brl(step.exempt)} não paga imposto."
            )
        elif step.status is ExemptionStatus.ABOVE_LIMIT:
            lines.append("  Não aplicada: as vendas passaram do limite.")
        else:
            lines.append("  Não aplicada: não houve lucro com ações para isentar.")
    return lines + _sources(step.rules)


def _bucket(step: BucketStep) -> list[str]:
    lines = [f"  {_BUCKET_LABELS[step.bucket]}"]
    if step.result:
        lines.append(f"    Resultado que conta para o imposto: {_result(step.result)}")
    else:
        lines.append("    Nenhum resultado tributável neste mês")
    if step.opening_loss or step.closing_loss:
        lines.append(
            f"    Prejuízo guardado: {brl(step.opening_loss)} no início, "
            f"{brl(step.loss_used)} usados, {brl(step.closing_loss)} para os próximos meses"
        )
    if step.taxable:
        lines.append(f"    Imposto: {_percent(step.rate)} de {brl(step.taxable)} = {brl(step.tax)}")
    else:
        lines.append("    Imposto: nenhum")
    return lines + [f"  {line}" for line in _sources(step.rules)]


def _irrf(explanation: MonthExplanation) -> list[str]:
    step = explanation.irrf
    if not (step.opening or step.withheld):
        return ["  Nenhum valor retido."]
    lines = [
        f"  Retido neste mês: {brl(step.withheld)}; saldo de meses anteriores: {brl(step.opening)}",
        f"  Descontado do imposto: {brl(step.used)}",
    ]
    if step.closing:
        if explanation.month.endswith("-12"):
            lines.append(
                f"  Sobra no fim do ano: {brl(step.closing)}, que não passa para janeiro; vai para "
                "a declaração de ajuste (operações comuns) ou pedido de restituição (day trade)"
            )
        else:
            lines.append(f"  Sobra para os próximos meses do mesmo ano: {brl(step.closing)}")
    return lines + _sources(step.rules)


def _payment(step: PaymentStep) -> list[str]:
    lines = [
        f"  Imposto {brl(step.tax)} - IRRF {brl(step.irrf_used)} = {brl(step.tax_due)}",
    ]
    if step.carried_in:
        lines.append(
            f"  + {brl(step.carried_in)} de meses anteriores, que não chegaram ao mínimo do DARF "
            f"= {brl(step.total)}"
        )
    if step.rounded:
        lines.append(f"  Arredondado para centavos: {brl(step.payable)}")
    if step.darf:
        lines.append(
            f"  DARF {step.darf.code}: {brl(step.darf.amount)}, vence em "
            f"{step.darf.due_date:%d/%m/%Y}"
        )
    elif step.carried_out:
        lines.append(
            f"  Sem DARF agora: {brl(step.carried_out)} é menos que o mínimo de "
            f"{brl(step.minimum)} e soma ao imposto dos próximos meses."
        )
    else:
        lines.append("  Nada a pagar.")
    return lines + _sources(step.rules)


def simulation_report(simulation: Simulation) -> str:
    before, after = simulation.before, simulation.after
    lines = [f"== Simulação de venda em {simulation.date:%d/%m/%Y} =="]
    lines += [
        f"  {_quantity(s.quantity)} {s.ticker} a {brl(s.unit_price)} = {brl(s.gross_value)}"
        for s in simulation.sales
    ]
    lines.append(
        f"  Custos informados: {brl(simulation.costs)}; IRRF informado: {brl(simulation.irrf)}"
    )
    if simulation.day_trades:
        lines.append(
            f"  Há compra no mesmo dia: {', '.join(simulation.day_trades)} entra como day trade, "
            "supondo a mesma corretora"
        )
    rows = [
        ("Imposto do mês", before.payment.tax_due, after.payment.tax_due),
        ("DARF", _darf(before), _darf(after)),
        ("Ganho isento", before.exemption.exempt, after.exemption.exempt),
        *_loss_rows(before, after),
    ]
    header = f"  {'':<36} {'antes':>16} {'depois':>16} {'diferença':>16}"
    lines += ["", f"Imposto de {_month_name(after.month)}", header]
    lines += [f"  {label:<36} {brl(b):>16} {brl(a):>16} {brl(a - b):>16}" for label, b, a in rows]
    if after.payment.carried_out:
        lines.append(
            f"  Sem DARF: {brl(after.payment.carried_out)} não chega ao mínimo de "
            f"{brl(after.payment.minimum)} e soma ao imposto dos próximos meses."
        )
    lines += ["", "Limite de isenção (só vendas comuns de ações)", *_room(simulation)]
    used = (*before.rule_refs(), *after.rule_refs())
    unverified = _sources(ref for ref in used if not ref.verified)
    if unverified:
        lines += ["", "Regras usadas e ainda não confirmadas", *unverified]
    lines += ["", ESTIMATE_NOTE]
    return "\n".join(lines)


def _darf(explanation: MonthExplanation) -> Decimal:
    return explanation.payment.darf.amount if explanation.payment.darf else ZERO


def _loss_rows(
    before: MonthExplanation, after: MonthExplanation
) -> list[tuple[str, Decimal, Decimal]]:
    old, new = before.assessment.loss_balances, after.assessment.loss_balances
    return [
        (f"Prejuízo guardado ({label})", old[bucket], new[bucket])
        for bucket, label in _BUCKET_LABELS.items()
        if old[bucket] or new[bucket]
    ]


def _room(simulation: Simulation) -> list[str]:
    room = simulation.exemption
    lines = [
        f"  Vendas de ações no mês: {brl(room.sales_before)} antes, {brl(room.sales_after)} "
        f"depois (limite: {brl(room.limit)})"
    ]
    if room.crossed:
        lines.append(
            "  Com esta simulação as vendas passam do limite: a isenção deixa de valer para todas "
            "as vendas de ações do mês."
        )
    elif room.sales_after > room.limit:
        lines.append("  As vendas do mês já passavam do limite antes da simulação.")
    else:
        lines.append(
            f"  Ainda cabem no limite deste mês: {brl(room.remaining)} em vendas de ações."
        )
    return lines
