"""Tax rules for investments abroad (Lei 14.754/2023; specs/011-foreign-investments).

Same contract as rules.py: every rule has its source and says whether it was confirmed in
the official text. "P&R" is Receita Federal's "Perguntas e Respostas IRPF 2026".
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from b3_ir.rules import Rule

_SINCE = date(2024, 1, 1)  # Lei 14.754/2023, art. 47, II

FOREIGN_RULES: tuple[Rule, ...] = (
    Rule(
        "foreign_rate",
        Decimal("0.15"),
        "Lei 14.754/2023, art. 2º, § 1º; IN RFB 2.180/2024, arts. 2º, § 2º, e 10",
        _SINCE,
        None,
        verified=True,
        description="Alíquota sobre o rendimento do ano no exterior, na declaração anual.",
    ),
    Rule(
        "foreign_no_exemption",
        "no_exemption",
        "Lei 14.754/2023, arts. 2º e 3º; P&R IRPF 2026, perguntas 639 a 641",
        _SINCE,
        None,
        verified=True,
        description="Não há isenção por valor de venda, nem DARF mensal.",
    ),
    Rule(
        "foreign_cash_basis",
        "year_received",
        "Lei 14.754/2023, art. 3º, § 2º; IN RFB 2.180/2024, art. 10, parágrafo único",
        _SINCE,
        None,
        verified=True,
        description="Rendimento entra no ano em que é recebido; ganho, na venda ou no resgate.",
    ),
    Rule(
        "foreign_exchange_rate",
        "ptax_closing_selling",
        "Lei 14.754/2023, art. 15; IN RFB 2.180/2024, art. 57",
        _SINCE,
        None,
        verified=True,
        description="Cotação de fechamento, para venda, do Banco Central, na data do fato.",
    ),
    Rule(
        "foreign_tax_exchange_rate",
        "ptax_closing_buying",
        "Lei 14.754/2023, art. 4º, § 2º; IN RFB 2.180/2024, art. 12, § 3º",
        _SINCE,
        None,
        verified=True,
        description="Imposto pago no exterior: cotação de fechamento, para compra, do pagamento.",
    ),
    Rule(
        "foreign_exchange_gain",
        "part_of_the_gain",
        "Lei 14.754/2023, art. 3º, § 1º, II, e § 2º; IN RFB 2.180/2024, art. 9º, II",
        _SINCE,
        None,
        verified=True,
        description="A variação do câmbio faz parte do ganho: custo e venda são postos em reais.",
    ),
    Rule(
        "foreign_average_cost",
        "weighted_average_in_reais",
        "Lei 7.713/1988, art. 16, § 2º; P&R IRPF 2026, perguntas 474 e 601",
        _SINCE,
        None,
        verified=True,
        description="Custo pela média ponderada das compras, cada uma em reais na sua data.",
    ),
    Rule(
        "foreign_loss_offset",
        "same_year_then_following",
        "Lei 14.754/2023, art. 9º; IN RFB 2.180/2024, art. 11",
        _SINCE,
        None,
        verified=True,
        description="Perda compensa rendimentos do ano e dos anos seguintes, sem correção.",
    ),
    Rule(
        "foreign_tax_credit",
        "treaty_or_reciprocity",
        "Lei 14.754/2023, art. 4º; IN RFB 2.180/2024, art. 12; P&R IRPF 2026, perguntas 136 e 142",
        _SINCE,
        None,
        verified=True,
        description="Imposto pago fora abate até o imposto daqui sobre o mesmo rendimento.",
    ),
    Rule(
        "foreign_opening_cost",
        "cost_in_the_return",
        "Lei 14.754/2023, art. 14, § 4º, II; IN RFB 2.180/2024, art. 50, § 2º, II",
        _SINCE,
        None,
        verified=False,
        description="Ativo anterior a 2024: custo em reais da declaração de 31/12/2023.",
    ),
    Rule(
        "foreign_operation_costs",
        "not_deducted",
        "Lei 14.754/2023, art. 2º, § 1º; IN RFB 2.180/2024, art. 10",
        _SINCE,
        None,
        verified=False,
        description="Corretagem e taxas ficam fora do custo e não reduzem o ganho.",
    ),
    Rule(
        "foreign_credit_limit",
        "taxed_income_within_asset_result",
        "Lei 14.754/2023, art. 4º, § 1º; IN RFB 2.180/2024, art. 12, §§ 1º e 2º",
        _SINCE,
        None,
        verified=False,
        description="Limite do abatimento quando há perdas ou outros ganhos no mesmo ativo.",
    ),
)

_BY_ID = {rule.id: rule for rule in FOREIGN_RULES}


def rate() -> Decimal:
    value = _BY_ID["foreign_rate"].value
    assert isinstance(value, Decimal)
    return value
