"""Everything b3-ir knows about a set of files, year by year.

Shared by the commands and the web page, so all of them show the same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import cached_property

from b3_ir.domain.annual import build_annual_report
from b3_ir.domain.assessment import assess_years
from b3_ir.domain.checklist import CheckItem, ReadNotes, build_checklist
from b3_ir.domain.closing import YearClosing, close_year
from b3_ir.domain.darfs import DarfStatus, darf_statuses
from b3_ir.domain.filing_guide import FilingGuide, build_guide
from b3_ir.domain.ledger import build_ledger
from b3_ir.domain.models import AnnualReport, Operation
from b3_ir.domain.panel import YearPanel, build_panel
from b3_ir.domain.positions import PositionLedger
from b3_ir.filing_map import load_filing_map
from b3_ir.inputs import Inputs
from b3_ir.selic import load_selic


@dataclass(frozen=True)
class YearView:
    report: AnnualReport
    panel: YearPanel
    guide: FilingGuide
    checks: list[CheckItem]


@dataclass
class Overview:
    inputs: Inputs
    operations: list[Operation]
    ledger: PositionLedger
    today: date

    @classmethod
    def build(cls, inputs: Inputs, today: date) -> Overview:
        operations = inputs.classified()
        ledger = build_ledger(operations, inputs.events)
        inputs.warnings.extend(w for w in ledger.warnings if w not in inputs.warnings)
        overview = cls(inputs, operations, ledger, today)
        inputs.warnings.extend(overview._darfs[1])
        return overview

    @cached_property
    def years(self) -> list[int]:
        """Every year from the first record on, those with nothing but a holding included.

        An asset kept without trades still goes in the return, so the list reaches the
        last finished year while there is a position.
        """
        found = (
            {op.trade_date.year for op in self.operations}
            | {item.payment_date.year for item in self.inputs.income}
            | {event.date.year for event in self.inputs.events}
        )
        if not found:
            return []
        last = max(found)
        if self.ledger.open_positions():
            last = max(last, self.today.year - 1)
        return list(range(min(found), last + 1))

    @cached_property
    def _darfs(self) -> tuple[list[DarfStatus], list[str]]:
        if not self.years:
            return darf_statuses([], self.inputs.payments, self.today, load_selic())
        assessed = assess_years(self.ledger.realized, self.years[-1], self.inputs.prior_losses)
        darfs = [month.darf for months in assessed.values() for month in months if month.darf]
        return darf_statuses(darfs, self.inputs.payments, self.today, load_selic())

    @property
    def darfs(self) -> list[DarfStatus]:
        return self._darfs[0]

    def closing(self, year: int) -> YearClosing:
        """What this year leaves to the next one; refused while the year is not over."""
        inputs = self.inputs
        return close_year(
            self.operations,
            inputs.events,
            inputs.prior_losses,
            inputs.unsupported,
            year,
            self.today,
        )

    def year(self, year: int) -> YearView:
        inputs = self.inputs
        report = build_annual_report(
            self.operations, inputs.events, inputs.income, year, inputs.prior_losses
        )
        panel = build_panel(self.ledger.realized, inputs.income, year, inputs.prior_losses)
        guide = build_guide(
            report,
            panel,
            inputs.income,
            inputs.events,
            inputs.payments,
            load_filing_map(year + 1),
        )
        notes = ReadNotes(inputs.unsupported, inputs.warnings, inputs.ignored)
        checks = build_checklist(
            report, guide, self.operations, inputs.income, self.darfs, notes, self.today
        )
        return YearView(report, panel, guide, checks)
