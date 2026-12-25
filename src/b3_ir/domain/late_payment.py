"""Fine and interest on a DARF paid after its due date (Lei 9.430/1996, art. 61)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from b3_ir import rules
from b3_ir.errors import B3IRError, UnsupportedOperationError
from b3_ir.money import ZERO, quantize_cents


@dataclass(frozen=True, slots=True)
class LatePayment:
    """Rates are fractions of the principal (``Decimal("0.0033")`` is 0.33%)."""

    principal: Decimal
    days_late: int
    fine_rate: Decimal
    fine: Decimal
    interest_rate: Decimal
    interest: Decimal
    total: Decimal
    warnings: tuple[str, ...] = ()


def _months_between(start: date, end: date) -> list[str]:
    """Months strictly between the months of the two dates, as ``YYYY-MM``."""
    first = start.year * 12 + start.month
    last = end.year * 12 + end.month - 1
    return [f"{index // 12:04d}-{index % 12 + 1:02d}" for index in range(first, last)]


def _interest_rate(due: date, payment: date, selic: Mapping[str, Decimal]) -> Decimal:
    """Selic of the months between due date and payment, plus 1% in the payment month.

    Art. 61, § 3º counts interest "a partir do primeiro dia do mês subseqüente ao
    vencimento do prazo": a payment still in the due month comes before that day, so not
    even the 1% applies. Sicalc's accumulated table agrees (0,00 when the debt falls due in
    the payment month, 1,00 when it fell due in the month before) and also shows that the
    monthly rates are added, not compounded.
    """
    if (payment.year, payment.month) == (due.year, due.month):
        return ZERO
    months = _months_between(due, payment)
    missing = [month for month in months if month not in selic]
    if missing:
        span = missing[0] if len(missing) == 1 else f"{missing[0]} a {missing[-1]}"
        raise UnsupportedOperationError(
            f"pagamento em {payment:%d/%m/%Y}",
            f"falta a taxa Selic de {span} na tabela do b3-ir; atualize o b3-ir "
            "ou, no código-fonte, rode python scripts/atualizar_selic.py. A taxa de um mês só "
            "é conhecida depois que ele termina",
        )
    payment_month, _ = rules.decimal_rule("late_interest_payment_month_rate", due)
    return sum((selic[month] for month in months), payment_month)


def late_payment(
    principal: Decimal, due: date, payment: date, selic: Mapping[str, Decimal]
) -> LatePayment:
    """Compute the legal additions for paying ``principal`` on ``payment``.

    ``selic`` maps ``YYYY-MM`` to the monthly rate as a fraction. Fine and interest are both
    computed on the principal and rounded separately, since the DARF has a field for each.
    """
    if principal <= ZERO:
        raise B3IRError("o valor do imposto deve ser maior que zero")
    days = max((payment - due).days, 0)
    if days == 0:
        return LatePayment(principal, 0, ZERO, ZERO, ZERO, ZERO, principal)

    daily, _ = rules.decimal_rule("late_fine_daily_rate", due)
    cap, _ = rules.decimal_rule("late_fine_cap", due)
    fine_rate = min(daily * days, cap)
    interest_rate = _interest_rate(due, payment, selic)

    rounding = rules.get("money_rounding", due)
    exact = (principal * fine_rate, principal * interest_rate)
    fine, interest = (quantize_cents(value, str(rounding.value)) for value in exact)
    warnings: tuple[str, ...] = ()
    if rounding.unverified and (fine, interest) != exact:
        warnings = (f"{rules.UNVERIFIED}: regras não confirmadas: money_rounding",)
    return LatePayment(
        principal=principal,
        days_late=days,
        fine_rate=fine_rate,
        fine=fine,
        interest_rate=interest_rate,
        interest=interest,
        total=principal + fine + interest,
        warnings=warnings,
    )
