"""What happened to each DARF: paid, due or overdue, with fine and interest."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir.domain.late_payment import LatePayment, late_payment
from b3_ir.domain.models import Darf, DarfPayment
from b3_ir.errors import UnsupportedOperationError
from b3_ir.money import CENT, ZERO, brl_text


class DarfState(StrEnum):
    PAID = "pago"
    DUE = "a_vencer"
    OVERDUE = "vencido"


@dataclass(frozen=True, slots=True)
class DarfStatus:
    darf: Darf
    state: DarfState
    paid: Decimal  # principal only
    remaining: Decimal
    payments: tuple[DarfPayment, ...]
    late: LatePayment | None  # additions for paying the rest on the reference date
    notes: tuple[str, ...]


def darf_statuses(
    darfs: Iterable[Darf],
    payments: Sequence[DarfPayment],
    today: date,
    selic: Mapping[str, Decimal],
) -> tuple[list[DarfStatus], list[str]]:
    """Match payments to DARFs by month; also return warnings about unmatched payments."""
    by_period: dict[str, list[DarfPayment]] = defaultdict(list)
    for payment in payments:
        by_period[payment.period].append(payment)
    statuses = [
        _status(darf, tuple(by_period.pop(darf.period, ())), today, selic) for darf in darfs
    ]
    warnings = [
        f"DARF pago de {period} (R$ {brl_text(sum((p.principal for p in extra), ZERO))}), mas a "
        "apuração não tem imposto a pagar nesse mês; confira o mês informado e se faltam arquivos"
        for period, extra in sorted(by_period.items())
    ]
    return statuses, warnings


def _status(
    darf: Darf, payments: tuple[DarfPayment, ...], today: date, selic: Mapping[str, Decimal]
) -> DarfStatus:
    paid = sum((p.principal for p in payments), ZERO)
    remaining = max(darf.amount - paid, ZERO)
    notes: list[str] = []
    late = None
    if remaining == ZERO:
        state = DarfState.PAID
    elif today <= darf.due_date:
        state = DarfState.DUE
    else:
        state = DarfState.OVERDUE
        try:
            late = late_payment(remaining, darf.due_date, today, selic)
        except UnsupportedOperationError as exc:
            notes.append(str(exc))
    if paid > darf.amount:
        notes.append(
            f"foram pagos R$ {brl_text(paid - darf.amount)} a mais que o imposto calculado; "
            "confira a apuração antes de pedir restituição"
        )
    elif ZERO < paid < darf.amount:
        notes.append(f"pagamento parcial: faltam R$ {brl_text(remaining)}")
    for payment in payments:
        if payment.date > today:
            notes.append(f"a data do pagamento ({payment.date:%d/%m/%Y}) ainda não chegou")
            continue
        try:
            expected = late_payment(payment.principal, darf.due_date, payment.date, selic)
        except UnsupportedOperationError as exc:
            notes.append(str(exc))
            continue
        additions = expected.fine + expected.interest
        # One cent of slack: how Sicalc rounds each addition is not confirmed.
        if payment.additions < additions - CENT:
            notes.append(
                f"pago em {payment.date:%d/%m/%Y} com R$ {brl_text(payment.additions)} de multa e "
                f"juros; o cálculo dá R$ {brl_text(additions)}"
            )
    return DarfStatus(
        darf=darf,
        state=state,
        paid=paid,
        remaining=remaining,
        payments=payments,
        late=late,
        notes=tuple(notes),
    )
