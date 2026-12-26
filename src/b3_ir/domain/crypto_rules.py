"""Tax rules of crypto assets held by individuals (specs/012-crypto-assets, Constitution I).

Same type of ``rules.py``, in a registry of its own: this tax has another rate table,
exemption and DARF code, and shares nothing with the stock exchange but the DARF minimum.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from b3_ir.errors import UnsupportedOperationError
from b3_ir.rules import Rule

# Crypto abroad left this tax on this date (Lei 14.754/2023); before it, both were together.
FIRST_YEAR = 2024
# Last year whose law was read in force (2026-12-26). Later years get a warning.
LAST_CHECKED_YEAR = 2026

_SINCE = date(FIRST_YEAR, 1, 1)

CRYPTO_RULES: tuple[Rule, ...] = (
    Rule(
        "crypto_gain_rate",
        Decimal("0.15"),
        "Lei 8.981/1995, art. 21, I (redação da Lei 13.259/2016); P&R IRPF 2026, pergunta 653",
        _SINCE,
        None,
        verified=True,
        description="Alíquota sobre o ganho de capital com criptoativos, na primeira faixa.",
    ),
    Rule(
        "crypto_first_band_limit",
        Decimal("5000000.00"),
        "Lei 8.981/1995, art. 21, I e § 3º (redação da Lei 13.259/2016)",
        _SINCE,
        None,
        verified=True,
        description="Ganho até o qual a alíquota é de 15%; acima dele o b3-ir não calcula.",
    ),
    Rule(
        "crypto_sale_exemption_limit",
        Decimal("35000.00"),
        "Lei 9.250/1995, art. 22, II; IN SRF 599/2005, art. 1º; Solução de Consulta Cosit 214/2021",
        _SINCE,
        None,
        verified=True,
        description="Limite mensal de vendas de todos os criptoativos, somados, para isenção.",
    ),
    Rule(
        "crypto_loss_offset",
        "none",
        "IN SRF 84/2001, art. 2º, parágrafo único",
        _SINCE,
        None,
        verified=True,
        description="Prejuízo de uma venda não compensa ganho de outra, nem no mesmo mês.",
    ),
    Rule(
        "crypto_darf_code",
        "4600",
        "P&R IRPF 2026, pergunta 653",
        _SINCE,
        date(2026, 3, 31),
        verified=True,
        description="Código de receita do DARF: ganhos de capital.",
    ),
    Rule(
        "crypto_darf_code",
        "4600",
        "Agenda Tributária de 29/05/2026; o ADE Codar 16/2026 já valia no vencimento",
        date(2026, 4, 1),
        date(2026, 4, 30),
        verified=False,
        description="Código de receita do DARF das vendas de abril de 2026.",
    ),
    Rule(
        "crypto_darf_code",
        "1897",
        "ADE Codar 16/2026; Agenda Tributária de 30/06/2026",
        date(2026, 5, 1),
        None,
        verified=True,
        description="Código de receita do DARF: ganho de capital na alienação de criptoativos.",
    ),
    Rule(
        "crypto_average_cost",
        "weighted_average",
        "por analogia, IN SRF 84/2001, arts. 13 e 16",
        _SINCE,
        None,
        verified=False,
        description="Custo médio ponderado das compras; a norma só o prevê para ações e quotas.",
    ),
    Rule(
        "crypto_report_limit",
        Decimal("30000.00"),
        "IN RFB 1.888/2019; P&R IRPF 2026, pergunta 473",
        _SINCE,
        date(2026, 6, 30),
        verified=True,
        description="Operações do mês sem corretora brasileira que obrigam a informar à Receita.",
    ),
    Rule(
        "crypto_report_limit",
        Decimal("35000.00"),
        "IN RFB 2.291/2025, arts. 5º, II e § 3º, 12, I, e 19, II",
        date(2026, 7, 1),
        None,
        verified=True,
        description="O mesmo limite, na DeCripto.",
    ),
    Rule(
        "crypto_return_minimum",
        Decimal("5000.00"),
        "P&R IRPF 2026, pergunta 473",
        _SINCE,
        None,
        verified=True,
        description="Custo de cada tipo de criptoativo a partir do qual ele entra na declaração.",
    ),
)

# P&R IRPF 2026, question 473. Only the names it lists; for others the investor chooses.
RETURN_GROUP = "08"
RETURN_CODES = {
    "BTC": "01",
    **dict.fromkeys(("ETH", "BNB", "XRP", "BCH", "LTC", "ADA", "SOL", "DOGE"), "02"),
    **dict.fromkeys(("USDT", "BRZ", "USDC", "BUSD", "TUSD", "DAI", "PAXG", "GUSD"), "03"),
}


def crypto_rule(rule_id: str, on: date) -> Rule:
    """The version of a rule in force on ``on``."""
    found = [rule for rule in CRYPTO_RULES if rule.id == rule_id]
    if not found:
        raise KeyError(f"regra desconhecida: {rule_id}")
    for rule in found:
        if rule.applies_on(on):
            return rule
    raise UnsupportedOperationError(rule_id, f"nenhuma regra vigente em {on.isoformat()}")


def crypto_amount(rule_id: str, on: date) -> Decimal:
    value = crypto_rule(rule_id, on).value
    if not isinstance(value, Decimal):
        raise TypeError(f"regra {rule_id} não é numérica")
    return value
