"""Single registry of tax rules (Constitution I).

Every rate, limit, code and date rule used by the domain comes from here, with its
legal source. ``verified=False`` means the value is a candidate that has not been
confirmed against the official text yet (research.md R1-R5): results that depend
on it are flagged ``UNVERIFIED``. Mirrored for humans in docs/regras-fiscais.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from b3_ir.errors import UnsupportedOperationError

UNVERIFIED = "UNVERIFIED"


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    value: Decimal | str
    source: str
    valid_from: date
    valid_to: date | None
    verified: bool
    description: str

    def applies_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)


_SINCE = date(2005, 1, 1)

_RULES: tuple[Rule, ...] = (
    Rule(
        "stock_swing_rate",
        Decimal("0.15"),
        "Lei 11.033/2004, art. 2º, II; IN RFB 1.585/2015, art. 57",
        _SINCE,
        None,
        verified=True,
        description="Alíquota sobre ganho líquido em operações comuns com ações e ETFs.",
    ),
    Rule(
        "day_trade_rate",
        Decimal("0.20"),
        "Lei 11.033/2004, art. 2º, I; IN RFB 1.585/2015, art. 65, § 11, I",
        _SINCE,
        None,
        verified=True,
        description="Alíquota sobre resultado de day trade.",
    ),
    Rule(
        "fii_rate",
        Decimal("0.20"),
        "Lei 8.668/1993, art. 18 (redação da Lei 9.779/1999); IN RFB 1.585/2015, art. 37",
        _SINCE,
        None,
        verified=True,
        description="Alíquota sobre ganho na alienação de cotas de FII.",
    ),
    Rule(
        "fiagro_rate",
        Decimal("0.20"),
        "Lei 8.668/1993, art. 20-D",
        date(2021, 3, 30),
        None,
        verified=True,
        description="Alíquota sobre ganho na alienação de cotas de Fiagro.",
    ),
    Rule(
        "stock_sale_exemption_limit",
        Decimal("20000.00"),
        "Lei 11.033/2004, art. 3º, I; IN RFB 1.585/2015, art. 59, I e § 2º",
        _SINCE,
        None,
        verified=True,
        description="Limite mensal de vendas de ações no mercado à vista para isenção.",
    ),
    Rule(
        "irrf_swing_rate",
        Decimal("0.00005"),
        "Lei 11.033/2004, art. 2º, § 1º, IV; IN RFB 1.585/2015, art. 63",
        _SINCE,
        None,
        verified=True,
        description="IRRF ('dedo-duro') sobre o valor de alienação em operações comuns.",
    ),
    Rule(
        "irrf_day_trade_rate",
        Decimal("0.01"),
        "Lei 9.959/2000, art. 8º; IN RFB 1.585/2015, art. 65",
        _SINCE,
        None,
        verified=True,
        description="IRRF sobre o resultado positivo de day trade.",
    ),
    Rule(
        "minimum_darf",
        Decimal("10.00"),
        "Lei 9.430/1996, art. 68",
        _SINCE,
        None,
        verified=True,
        description="Valor mínimo de DARF; abaixo disso o imposto acumula para o mês seguinte.",
    ),
    Rule(
        "darf_code_variable_income",
        "6015",
        "Receita Federal, Agenda Tributária (IRPF - Ganhos líquidos em operações em bolsa)",
        _SINCE,
        None,
        verified=True,
        description="Código de receita do DARF de ganhos líquidos em bolsa (pessoa física).",
    ),
    Rule(
        "darf_due_rule",
        "last_business_day_next_month",
        "IN RFB 1.585/2015, art. 56, § 5º",
        _SINCE,
        None,
        verified=True,
        description="Vencimento no último dia útil do mês seguinte ao da apuração.",
    ),
    Rule(
        "jcp_withholding_rate",
        Decimal("0.15"),
        "Lei 9.249/1995, art. 9º, § 2º (redação anterior à LC 224/2025)",
        _SINCE,
        date(2025, 12, 31),
        verified=True,
        description="IRRF exclusivo na fonte sobre juros sobre capital próprio.",
    ),
    Rule(
        "jcp_withholding_rate",
        Decimal("0.175"),
        "Lei 9.249/1995, art. 9º, § 2º (redação da LC 224/2025, art. 8º; efeitos art. 14, III)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="IRRF exclusivo na fonte sobre juros sobre capital próprio.",
    ),
    Rule(
        "dividend_monthly_threshold",
        Decimal("50000.00"),
        "Lei 9.250/1995, art. 6º-A (incluído pela Lei 15.270/2025)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="Limite mensal de dividendos por empresa acima do qual há retenção.",
    ),
    Rule(
        "dividend_withholding_rate",
        Decimal("0.10"),
        "Lei 9.250/1995, art. 6º-A (incluído pela Lei 15.270/2025)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="Retenção sobre o total de dividendos do mês acima do limite mensal.",
    ),
    Rule(
        "minimum_tax_threshold",
        Decimal("600000.00"),
        "Lei 9.250/1995, art. 16-A (incluído pela Lei 15.270/2025)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="Renda anual acima da qual há tributação mínima (IRPFM).",
    ),
    Rule(
        "minimum_tax_full_rate_income",
        Decimal("1200000.00"),
        "Lei 9.250/1995, art. 16-A, § 2º, I (incluído pela Lei 15.270/2025)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="Renda anual a partir da qual a tributação mínima usa a alíquota máxima.",
    ),
    Rule(
        "minimum_tax_max_rate",
        Decimal("0.10"),
        "Lei 9.250/1995, art. 16-A, § 2º (incluído pela Lei 15.270/2025)",
        date(2026, 1, 1),
        None,
        verified=True,
        description="Alíquota máxima da tributação mínima; até a renda máxima, sobe em linha reta.",
    ),
    Rule(
        "money_rounding",
        "half_up",
        "Perguntas e Respostas IRPF 2026, pergunta 639 (exemplos; não há regra escrita)",
        _SINCE,
        None,
        verified=False,
        description="Arredondamento de valores finais para centavos.",
    ),
    Rule(
        "late_fine_daily_rate",
        Decimal("0.0033"),
        "Lei 9.430/1996, art. 61, caput e § 1º",
        _SINCE,
        None,
        verified=True,
        description="Multa de mora por dia de atraso, do dia seguinte ao vencimento ao pagamento.",
    ),
    Rule(
        "late_fine_cap",
        Decimal("0.20"),
        "Lei 9.430/1996, art. 61, § 2º",
        _SINCE,
        None,
        verified=True,
        description="Limite da multa de mora.",
    ),
    Rule(
        "late_interest_payment_month_rate",
        Decimal("0.01"),
        "Lei 9.430/1996, art. 61, § 3º, e art. 5º, § 3º",
        _SINCE,
        None,
        verified=True,
        description="Juros de mora no mês do pagamento, somados à Selic dos meses anteriores.",
    ),
    Rule(
        "average_cost",
        "weighted_average",
        "Lei 8.981/1995, art. 72, § 2º, a; IN RFB 1.585/2015, arts. 56, § 3º, e 58",
        _SINCE,
        None,
        verified=True,
        description="Custo pela média ponderada das compras; custos da operação dedutíveis.",
    ),
    Rule(
        "option_premium",
        "premium_result_or_underlying_cost",
        "IN RFB 1.585/2015, art. 60",
        _SINCE,
        None,
        verified=True,
        description="Prêmio é resultado ao encerrar ou vencer; no exercício, compõe o ativo.",
    ),
    Rule(
        "futures_result",
        "sum_of_daily_adjustments_at_closing",
        "Lei 11.051/2004, art. 32, §§ 1º e 2º, II; IN RFB 1.585/2015, arts. 57 e 61",
        _SINCE,
        None,
        verified=True,
        description="Futuros: soma dos ajustes diários, no mês em que a posição é encerrada.",
    ),
    Rule(
        "subscription_right_sale",
        "common_gain_without_exemption",
        "Solução de Consulta Cosit 166/2021; IN RFB 1.585/2015, arts. 57 e 58",
        _SINCE,
        None,
        verified=True,
        description="Venda em bolsa de direito de subscrição: 15%, sem a isenção de R$ 20 mil.",
    ),
    Rule(
        "day_trade_matching",
        "same_day_asset_and_broker",
        "Lei 9.959/2000, art. 8º, § 1º; IN RFB 1.585/2015, art. 65, §§ 1º a 3º",
        _SINCE,
        None,
        verified=True,
        description="Compra e venda no mesmo dia, do mesmo ativo, na mesma instituição.",
    ),
    Rule(
        "loss_offset_common",
        "common_gains",
        "IN RFB 1.585/2015, art. 64 e parágrafo único",
        _SINCE,
        None,
        verified=True,
        description="Prejuízo comum compensa ganhos comuns do mês e dos meses seguintes.",
    ),
    Rule(
        "loss_offset_day_trade",
        "day_trade_gains",
        "IN RFB 1.585/2015, art. 65, §§ 10 e 11",
        _SINCE,
        None,
        verified=True,
        description="Prejuízo de day trade só compensa ganhos de day trade.",
    ),
    Rule(
        "loss_offset_fii",
        "fii_gains",
        "IN RFB 1.585/2015, art. 37, § 2º; Receita Federal, Manual do ReVar (grupo FII/Fiagro)",
        _SINCE,
        None,
        verified=True,
        description="Prejuízo com FII ou Fiagro só compensa ganhos com FII ou Fiagro.",
    ),
    Rule(
        "irrf_offset",
        "same_month_then_following",
        "Lei 11.033/2004, art. 2º, § 7º; IN RFB 1.585/2015, art. 65, §§ 8º e 9º",
        _SINCE,
        None,
        verified=True,
        description="IRRF deduzido do imposto do mês e, se sobrar, dos meses seguintes do ano.",
    ),
)

RULES: dict[str, tuple[Rule, ...]] = {}
for _rule in _RULES:
    RULES[_rule.id] = (*RULES.get(_rule.id, ()), _rule)


@dataclass(frozen=True, slots=True)
class RuleValue:
    """A rule resolved for a date, with the flag that consumers must propagate."""

    rule: Rule

    @property
    def value(self) -> Decimal | str:
        return self.rule.value

    @property
    def unverified(self) -> bool:
        return not self.rule.verified


def get(rule_id: str, on: date) -> RuleValue:
    """Resolve a rule valid on ``on``; refuse when no version covers that date."""
    candidates = RULES.get(rule_id)
    if candidates is None:
        raise KeyError(f"regra desconhecida: {rule_id}")
    for rule in candidates:
        if rule.applies_on(on):
            return RuleValue(rule)
    raise UnsupportedOperationError(rule_id, f"nenhuma regra vigente em {on.isoformat()}")


def decimal_rule(rule_id: str, on: date) -> tuple[Decimal, bool]:
    """Resolve a numeric rule; returns (value, unverified)."""
    resolved = get(rule_id, on)
    if not isinstance(resolved.value, Decimal):
        raise TypeError(f"regra {rule_id} não é numérica")
    return resolved.value, resolved.unverified
