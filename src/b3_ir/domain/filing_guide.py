"""The annual return as a list of values to copy, each with the field it goes in."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from b3_ir.domain.assessment import BUCKET_COMMON, BUCKET_DAY, BUCKET_FII
from b3_ir.domain.models import (
    AnnualReport,
    AssetClass,
    AssetEntry,
    CorporateEvent,
    DarfPayment,
    EventKind,
    IncomeEntry,
    IncomeKind,
    LedgerEvent,
    OpeningPosition,
)
from b3_ir.domain.panel import PanelMonth, YearPanel
from b3_ir.money import ZERO, brl_text, quantize_cents


@dataclass(frozen=True, slots=True)
class FilingField:
    """Where a value goes. ``minimum`` is the cost from which an asset must be declared."""

    path: tuple[str, ...]
    verified: bool
    source: str
    checked_on: date
    doubt: str = ""
    minimum: Decimal | None = None
    minimum_inclusive: bool = False


@dataclass(frozen=True, slots=True)
class FilingMap:
    exercise: int
    fields: Mapping[str, FilingField]


class Step(StrEnum):
    ASSETS = "patrimonio"
    INCOME = "rendimentos"
    MONTHLY = "renda_variavel"


@dataclass(frozen=True, slots=True)
class GuideValue:
    label: str
    amount: Decimal | None  # None: b3-ir does not know it; see the notes


@dataclass(frozen=True, slots=True)
class GuideEntry:
    id: str
    step: Step
    title: str
    path: tuple[str, ...]
    values: tuple[GuideValue, ...]
    description: str  # ready to paste in the form's "Descrição", when it has one
    notes: tuple[str, ...]
    verified: bool  # the path, not the amount
    source: str
    optional: bool = False  # below the amount from which it must be declared

    @property
    def where(self) -> str:
        return " › ".join(self.path)  # noqa: RUF001 - breadcrumb, as in the manual


@dataclass(frozen=True, slots=True)
class FilingGuide:
    year: int  # calendar year
    exercise: int
    names_from: int  # exercise whose field names are used
    notice: str
    entries: tuple[GuideEntry, ...]


_NOUNS = {
    AssetClass.STOCK: ("ação", "ações"),
    AssetClass.FII: ("cota do FII", "cotas do FII"),
    AssetClass.ETF: ("cota do ETF", "cotas do ETF"),
    AssetClass.BDR: ("BDR", "BDRs"),
    AssetClass.FIAGRO: ("cota do Fiagro", "cotas do Fiagro"),
    AssetClass.OPTION: ("opção", "opções"),
}
_CNPJ = "O b3-ir não tem o CNPJ: copie do informe de rendimentos."
_INCOME_TITLES = {
    IncomeKind.DIVIDEND: "Dividendos",
    IncomeKind.JCP: "Juros sobre capital próprio",
    IncomeKind.FII_INCOME: "Rendimentos",
    IncomeKind.LENDING_FEE: "Aluguel de ações",
    IncomeKind.LENDING_REFUND: "Reembolso de proventos (ações alugadas)",
}


def build_guide(
    report: AnnualReport,
    panel: YearPanel,
    income: Iterable[IncomeEntry],
    events: Sequence[LedgerEvent],
    payments: Sequence[DarfPayment],
    names: FilingMap,
) -> FilingGuide:
    year = report.year
    exercise = year + 1
    notice = ""
    if names.exercise != exercise:
        notice = (
            f"O b3-ir ainda não tem os nomes dos campos da declaração de {exercise}. Estes são "
            f"os de {names.exercise} e podem mudar; os valores não dependem deles."
        )
    return FilingGuide(
        year=year,
        exercise=exercise,
        names_from=names.exercise,
        notice=notice,
        entries=(
            *_assets(report, events, names),
            *_income(year, income, names),
            *_exempt_gains(panel, names),
            *_bonuses(year, events, names),
            *_monthly(panel, report, payments, names),
        ),
    )


def _cents(value: Decimal) -> Decimal:
    return quantize_cents(value, "half_up")


def _field_notes(field: FilingField) -> tuple[str, ...]:
    return () if field.verified else (field.doubt,)


def _quantity(value: Decimal) -> str:
    return f"{value.normalize():f}".replace(".", ",")


def _describe(asset: AssetEntry, year: int) -> str:
    one, many = _NOUNS[asset.asset_class]
    if asset.quantity == ZERO:
        return f"{asset.ticker}: posição encerrada em {year}"
    noun = one if asset.quantity == 1 else many
    return (
        f"{_quantity(asset.quantity)} {noun} {asset.ticker}, "
        f"custo médio de R$ {brl_text(asset.average_price)}"
    )


def _assets(
    report: AnnualReport, events: Sequence[LedgerEvent], names: FilingMap
) -> Iterator[GuideEntry]:
    year = report.year
    stated = {e.ticker: e.date for e in events if isinstance(e, OpeningPosition)}
    # The amount to declare from is per company (or fund), not per ticker.
    company_cost: dict[tuple[AssetClass, str], Decimal] = defaultdict(lambda: ZERO)
    for asset in report.assets:
        company_cost[_company(asset)] += max(asset.cost, asset.cost_previous_year)
    for asset in report.assets:
        field = names.fields[asset.asset_class.value]
        notes = list(_field_notes(field))
        since = stated.get(asset.ticker)
        amounts: list[Decimal | None] = [_cents(asset.cost_previous_year), _cents(asset.cost)]
        for index, day in enumerate((date(year - 1, 12, 31), date(year, 12, 31))):
            if since is not None and day < since:
                amounts[index] = None
        if None in amounts:
            notes.append(
                "O valor em branco é anterior ao saldo inicial que você informou: use o da sua "
                "declaração anterior."
            )
        optional = None not in amounts and not _must_declare(field, company_cost[_company(asset)])
        if optional:
            notes.append("Dispensado pelo valor. Você pode declarar mesmo assim.")
        notes.append(_CNPJ)
        yield GuideEntry(
            id=f"bem-{asset.ticker}",
            step=Step.ASSETS,
            title=asset.ticker,
            path=field.path,
            values=(
                GuideValue(f"Situação em 31/12/{year - 1}", amounts[0]),
                GuideValue(f"Situação em 31/12/{year}", amounts[1]),
            ),
            description=_describe(asset, year),
            notes=tuple(notes),
            verified=field.verified,
            source=field.source,
            optional=optional,
        )


def _company(asset: AssetEntry) -> tuple[AssetClass, str]:
    is_stock = asset.asset_class is AssetClass.STOCK
    return asset.asset_class, asset.ticker[:4] if is_stock else asset.ticker


def _must_declare(field: FilingField, cost: Decimal) -> bool:
    if field.minimum is None:
        return True
    return cost >= field.minimum if field.minimum_inclusive else cost > field.minimum


def _income(year: int, income: Iterable[IncomeEntry], names: FilingMap) -> Iterator[GuideEntry]:
    totals: dict[tuple[IncomeKind, str], Decimal] = defaultdict(lambda: ZERO)
    for item in income:
        if item.payment_date.year == year:
            totals[(item.kind, item.ticker)] += item.gross
    order = list(IncomeKind)
    for (kind, ticker), total in sorted(
        totals.items(), key=lambda pair: (order.index(pair[0][0]), pair[0][1])
    ):
        field = names.fields[kind.value]
        notes = [*_field_notes(field)]
        description = ""
        if kind is IncomeKind.JCP:
            notes.append(
                "Confira no informe de rendimentos se o valor do extrato é o líquido, já sem o "
                "imposto retido na fonte."
            )
        if kind is IncomeKind.FII_INCOME:
            description = f"Rendimentos distribuídos por {ticker}"
            notes.append(
                "Isento só se o fundo tiver ao menos 100 cotistas e você tiver menos de 10% das "
                "cotas."
            )
        if kind is IncomeKind.LENDING_FEE:
            description = f"Remuneração do empréstimo de {ticker}"
            notes.append(
                "Declare o valor líquido, já sem o imposto retido na fonte. Confira no informe de "
                "rendimentos do empréstimo de ativos, na Área do Investidor da B3."
            )
        if kind is IncomeKind.LENDING_REFUND:
            description = f"Reembolso de proventos de {ticker} durante o empréstimo das ações"
        notes.append(_CNPJ)
        yield GuideEntry(
            id=f"{kind.value}-{ticker}",
            step=Step.INCOME,
            title=f"{_INCOME_TITLES[kind]} de {ticker}",
            path=field.path,
            values=(GuideValue("Valor recebido no ano", _cents(total)),),
            description=description,
            notes=tuple(notes),
            verified=field.verified,
            source=field.source,
        )


def _exempt_gains(panel: YearPanel, names: FilingMap) -> Iterator[GuideEntry]:
    total = sum((m.exempt for m in panel.months), ZERO)
    if total == ZERO:
        return
    field = names.fields["ganhos_isentos"]
    yield GuideEntry(
        id="ganhos-isentos",
        step=Step.INCOME,
        title="Lucro isento na venda de ações",
        path=field.path,
        values=(GuideValue("Ganhos do ano", _cents(total)),),
        description="",
        notes=(
            *_field_notes(field),
            "Soma dos meses em que você vendeu até R$ 20 mil em ações e teve lucro.",
        ),
        verified=field.verified,
        source=field.source,
    )


def _bonuses(year: int, events: Sequence[LedgerEvent], names: FilingMap) -> Iterator[GuideEntry]:
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for event in events:
        if (
            isinstance(event, CorporateEvent)
            and event.kind is EventKind.BONUS
            and event.date.year == year
        ):
            totals[event.ticker] += event.quantity_delta * (event.unit_cost or ZERO)
    field = names.fields["bonificacao"]
    for ticker, total in sorted(totals.items()):
        if total == ZERO:
            continue
        yield GuideEntry(
            id=f"bonificacao-{ticker}",
            step=Step.INCOME,
            title=f"Bonificação em ações de {ticker}",
            path=field.path,
            values=(GuideValue("Valor recebido no ano", _cents(total)),),
            description="",
            notes=(
                *_field_notes(field),
                "Quantidade recebida vezes o custo por ação que a empresa informou.",
                _CNPJ,
            ),
            verified=field.verified,
            source=field.source,
        )


def _monthly(
    panel: YearPanel,
    report: AnnualReport,
    payments: Sequence[DarfPayment],
    names: FilingMap,
) -> Iterator[GuideEntry]:
    field = names.fields["renda_variavel"]
    paid: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for payment in payments:
        paid[payment.period] += payment.principal

    unpaid = {
        m.darf.period: m.darf.amount for m in report.monthly_table if m.darf and not paid[m.month]
    }

    def entry(
        key: str, title: str, values: tuple[GuideValue, ...], notes: tuple[str, ...]
    ) -> GuideEntry:
        return GuideEntry(
            id=key,
            step=Step.MONTHLY,
            title=title,
            path=field.path,
            values=values,
            description="",
            notes=(*_field_notes(field), *notes),
            verified=field.verified,
            source=field.source,
        )

    if any(panel.opening_losses.values()):
        yield entry(
            "prejuizo-anterior",
            "Prejuízo do ano anterior",
            tuple(
                GuideValue(label, _cents(panel.opening_losses[bucket])) for bucket, label in _GROUPS
            ),
            ("O manual da Receita não diz se este valor leva sinal de menos: confira na tela.",),
        )
    for month in panel.months:
        if not (_active(month) or paid[month.month]):
            continue
        year, number = month.month.split("-")
        notes = []
        if month.exempt:
            notes.append(
                f"O lucro isento de R$ {brl_text(month.exempt)} fica fora daqui: ele vai em "
                "Rendimentos."
            )
        tax_paid: Decimal | None = _cents(paid[month.month])
        if month.month in unpaid:
            tax_paid = None
            notes.append(
                f"DARF de R$ {brl_text(unpaid[month.month])} sem pagamento informado. Informe só o "
                "imposto que você pagou."
            )
        yield entry(
            f"mes-{month.month}",
            f"{number}/{year}",
            (
                *(GuideValue(label, _cents(month.results[bucket])) for bucket, label in _GROUPS),
                GuideValue("IRRF em Operações Comuns", _cents(month.irrf_common)),
                GuideValue("IRRF em Day-Trade", _cents(month.irrf_day_trade)),
                GuideValue("Imposto pago - DARF 6015", tax_paid),
            ),
            tuple(notes),
        )


_GROUPS = (
    (BUCKET_COMMON, "Operações Comuns"),
    (BUCKET_DAY, "Operações Day-Trade"),
    (BUCKET_FII, "Operações com FII/FIAGRO"),
)


def _active(month: PanelMonth) -> bool:
    return any((*month.results.values(), month.exempt, month.irrf_common, month.irrf_day_trade))
