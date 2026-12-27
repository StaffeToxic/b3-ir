"""Taxes printed by Receita in "Perguntas e Respostas IRPF 2026", question 639."""

from decimal import Decimal

import pytest

from b3_ir.money import quantize_cents


@pytest.mark.parametrize(
    ("gain", "tax"),
    [
        ("48651.30", "7297.70"),  # 7,297.695
        ("166606.50", "24990.98"),  # 24,990.975
        ("14174.10", "2126.12"),  # 2,126.115
        ("49707.30", "7456.10"),  # 7,456.095
        ("168882.50", "25332.38"),  # 25,332.375
    ],
)
def test_half_a_cent_as_in_the_official_examples(gain: str, tax: str) -> None:
    assert quantize_cents(Decimal(gain) * Decimal("0.15"), "half_up") == Decimal(tax)
