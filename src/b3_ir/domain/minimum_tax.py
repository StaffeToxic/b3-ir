"""Minimum tax on high incomes, IRPFM (Lei 9.250/1995, art. 16-A; specs/006-minimum-tax)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from b3_ir import rules
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.explain import explain
from b3_ir.domain.models import IncomeEntry, IncomeKind, PriorBalance
from b3_ir.domain.positions import RealizedResult
from b3_ir.errors import B3IRError, UnsupportedOperationError
from b3_ir.money import ZERO, quantize_cents

FIRST_YEAR = 2026
OPEN_POINTS = (
    f"{rules.UNVERIFIED}: a lei não diz se o ganho na bolsa entra antes ou depois de compensar "
    "prejuízos, nem cita o lucro isento até R$ 20 mil; aqui entram o ganho já compensado e o "
    "lucro isento"
)
NO_REDUCTION = (
    "o redutor pelo imposto que a empresa já pagou (Lei 9.250/1995, art. 16-B) depende do balanço "
    "dela e não foi calculado: o imposto pode ser menor"
)


@dataclass(frozen=True, slots=True)
class ExchangeIncome:
    """What the files tell about one year, for the minimum tax."""

    net_gains: Decimal  # taxed each month, after offsetting losses
    exempt_gains: Decimal
    dividends: Decimal
    jcp: Decimal
    fund_income: Decimal  # FII and Fiagro: outside the base
    tax_on_gains: Decimal
    tax_on_jcp: Decimal
    dividend_withholding: Decimal  # estimated by art. 6º-A


@dataclass(frozen=True, slots=True)
class OtherAmounts:
    """What only the investor knows, all for the same year."""

    income: Decimal = ZERO
    return_tax: Decimal = ZERO  # due in the annual return, art. 12
    other_tax: Decimal = ZERO  # exclusive or definitive, on ``income``
    excluded_dividends: Decimal = ZERO  # art. 16-A, § 1º, XII
    dividend_withholding: Decimal | None = None  # from the statement of the payer

    def __post_init__(self) -> None:
        amounts = (
            self.income,
            self.return_tax,
            self.other_tax,
            self.excluded_dividends,
            self.dividend_withholding or ZERO,
        )
        if any(amount < ZERO for amount in amounts):
            raise B3IRError("os valores do imposto mínimo não podem ser negativos")


@dataclass(frozen=True, slots=True)
class MinimumTax:
    year: int
    exchange: ExchangeIncome
    other: OtherAmounts
    base: Decimal
    threshold: Decimal
    rate: Decimal
    gross_tax: Decimal
    tax_paid: Decimal
    tax_due: Decimal
    dividend_withholding: Decimal
    balance: Decimal  # added to the annual return; negative is an amount to get back
    warnings: tuple[str, ...]


def _withheld_on_dividends(dividends: Iterable[IncomeEntry], year: int) -> Decimal:
    """10% of the whole month once one company pays more than the limit (art. 6º-A)."""
    limit, _ = rules.decimal_rule("dividend_monthly_threshold", date(year, 1, 1))
    rate, _ = rules.decimal_rule("dividend_withholding_rate", date(year, 1, 1))
    paid: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
    for item in dividends:
        paid[(item.ticker[:4], item.payment_date.month)] += item.gross
    return sum((total * rate for total in paid.values() if total > limit), ZERO)


def exchange_income(
    realized: Sequence[RealizedResult],
    income: Iterable[IncomeEntry],
    year: int,
    prior_losses: Sequence[PriorBalance] = (),
) -> ExchangeIncome:
    if year < FIRST_YEAR:
        raise UnsupportedOperationError(
            f"imposto mínimo de {year}", f"ele só existe a partir de {FIRST_YEAR}"
        )
    gains = exempt = tax = ZERO
    for month in assess_years(realized, year, prior_losses)[year]:
        step = explain(realized, year, int(month.month[-2:]), prior_losses)
        gains += sum((bucket.taxable for bucket in step.buckets), ZERO)
        tax += step.payment.tax
        exempt += month.exempt
    received = [item for item in income if item.payment_date.year == year]

    def of(kind: IncomeKind) -> list[IncomeEntry]:
        return [item for item in received if item.kind is kind]

    def total(kind: IncomeKind) -> Decimal:
        return sum((item.gross for item in of(kind)), ZERO)

    jcp_tax = ZERO
    for item in of(IncomeKind.JCP):
        rate, _ = rules.decimal_rule("jcp_withholding_rate", item.payment_date)
        jcp_tax += item.withheld or item.gross * rate
    return ExchangeIncome(
        net_gains=gains,
        exempt_gains=exempt,
        dividends=total(IncomeKind.DIVIDEND),
        jcp=total(IncomeKind.JCP),
        fund_income=total(IncomeKind.FII_INCOME),
        tax_on_gains=tax,
        tax_on_jcp=jcp_tax,
        dividend_withholding=_withheld_on_dividends(of(IncomeKind.DIVIDEND), year),
    )


def _reais(value: Decimal) -> str:
    """25695.20 -> "R$ 25.695,20": amounts here are large enough to need the separator."""
    return f"R$ {value:,.2f}".translate(str.maketrans(",.", ".,"))


def verdict(result: MinimumTax) -> str:
    if result.rate == ZERO:
        return (
            f"A renda não passa de {_reais(result.threshold)}: não há imposto mínimo. Só vale "
            "se todos os seus rendimentos do ano estiverem na conta."
        )
    if result.balance > ZERO:
        return f"Estimativa: {_reais(result.balance)} a mais na declaração anual."
    if result.balance < ZERO:
        return f"Estimativa: {_reais(-result.balance)} a seu favor na declaração anual."
    return "Estimativa: nada a mais. O imposto já pago cobre o mínimo."


def _rate(base: Decimal, year: int) -> tuple[Decimal, Decimal]:
    """Return (threshold, rate). The law's REND/60.000 - 10 is this straight line, in percent."""
    start = date(year, 1, 1)
    threshold, _ = rules.decimal_rule("minimum_tax_threshold", start)
    full, _ = rules.decimal_rule("minimum_tax_full_rate_income", start)
    top, _ = rules.decimal_rule("minimum_tax_max_rate", start)
    if base <= threshold:
        return threshold, ZERO
    return threshold, min(top, top * (base - threshold) / (full - threshold))


def minimum_tax(exchange: ExchangeIncome, other: OtherAmounts, year: int) -> MinimumTax:
    if other.excluded_dividends > exchange.dividends:
        raise B3IRError("os dividendos fora da conta passam dos dividendos lidos nos arquivos")
    base = (
        exchange.net_gains
        + exchange.exempt_gains
        + exchange.dividends
        - other.excluded_dividends
        + exchange.jcp
        + other.income
    )
    threshold, rate = _rate(base, year)
    rounding = str(rules.get("money_rounding", date(year, 12, 31)).value)

    def cents(value: Decimal) -> Decimal:
        return quantize_cents(value, rounding)

    gross = cents(base * rate)
    paid = cents(other.return_tax + other.other_tax + exchange.tax_on_gains + exchange.tax_on_jcp)
    due = max(gross - paid, ZERO)
    withheld = other.dividend_withholding
    warnings = [OPEN_POINTS]
    if withheld is None:
        withheld = exchange.dividend_withholding
        if withheld > ZERO and other.excluded_dividends > ZERO:
            # Excluded dividends are not withheld on, and the files do not tell which they are.
            raise B3IRError(
                "informe também o imposto retido sobre dividendos: com parte deles fora da conta, "
                "não dá para estimar"
            )
        if withheld > ZERO:
            warnings.append(
                "a retenção de 10% sobre dividendos foi estimada (Lei 9.250/1995, art. 6º-A); "
                "confira no informe de rendimentos e informe o valor certo"
            )
    if exchange.dividends > other.excluded_dividends:
        warnings.append(
            "dividendos de lucros até 2025, aprovados até 31/12/2025 e pagos até 2028 como "
            "aprovado, ficam fora da conta (Lei 9.250/1995, art. 16-A, § 1º, XII); informe-os"
        )
    if exchange.fund_income > ZERO:
        warnings.append(
            "rendimentos de FII e Fiagro ficaram fora da conta: vale para fundo com 100 cotistas "
            "ou mais, negociado só em bolsa ou balcão (Lei 9.250/1995, art. 16-A, § 1º, V)"
        )
    if due > ZERO:
        warnings.append(NO_REDUCTION)
    withheld = cents(withheld)
    return MinimumTax(
        year=year,
        exchange=exchange,
        other=other,
        base=base,
        threshold=threshold,
        rate=rate,
        gross_tax=gross,
        tax_paid=paid,
        tax_due=due,
        dividend_withholding=withheld,
        balance=due - withheld,
        warnings=tuple(warnings),
    )
