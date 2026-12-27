"""Reports as CSV files for spreadsheets (contracts/cli.md).

UTF-8 with BOM, ';' separator and decimal comma, so Excel in Portuguese opens the
files with the right columns and numbers.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from b3_ir.domain.assessment import LISTED_WHEN_USED
from b3_ir.domain.closing import YearClosing
from b3_ir.domain.models import AnnualReport, Category, Position
from b3_ir.money import ZERO, quantize_cents

FILES = (
    "bens_e_direitos.csv",
    "renda_variavel.csv",
    "rendimentos_isentos.csv",
    "tributacao_exclusiva.csv",
)
POSITIONS_FILE = "posicoes.csv"


def _brl(value: Decimal) -> str:
    return f"{quantize_cents(value, 'half_up'):f}".replace(".", ",")


def _qty(value: Decimal) -> str:
    return f"{value.normalize():f}".replace(".", ",")


_NUMBER = re.compile(r"-?[\d.,]+")


def _plain_text(cell: str) -> str:
    """Keep a spreadsheet from running a name typed in a file as a formula."""
    formula = cell[:1] in {"=", "+", "-", "@", "\t", "\r"} and not _NUMBER.fullmatch(cell)
    return f"'{cell}" if formula else cell


def _write(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\r\n")
        writer.writerow(header)
        writer.writerows([_plain_text(cell) for cell in row] for row in rows)


def _quoted(text: str) -> str:
    return '"' + text.replace('"', '""') + '"' if text else ""


def closing_csv(closing: YearClosing) -> str:
    """The balances in the format of the manual CSV, ready to be sent with next year's files.

    The unit cost keeps every digit: rounding it would change the total cost.
    """
    # Only futures are kept apart by broker; without them the file has no such column.
    with_broker = any(row.broker for row in closing.rows)
    lines = ["data;tipo;ticker;quantidade;preco" + (";corretora" if with_broker else "")]
    for row in closing.rows:
        quantity = "" if row.quantity is None else _qty(row.quantity)
        price = f"{row.price:f}".replace(".", ",")
        line = f"{row.date};{row.kind};{row.ticker};{quantity};{price}"
        lines.append(f"{line};{_quoted(row.broker)}" if with_broker else line)
    return "\r\n".join(lines) + "\r\n"


def write_annual_csv(report: AnnualReport, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = [out_dir / name for name in FILES]
    _write(
        paths[0],
        [
            "ticker",
            "classe",
            "quantidade",
            f"situacao_{report.year - 1}",
            f"situacao_{report.year}",
        ],
        [
            [
                a.ticker,
                a.asset_class.value,
                _qty(a.quantity),
                _brl(a.cost_previous_year),
                _brl(a.cost),
            ]
            for a in report.assets
        ],
    )
    categories = [
        c
        for c in Category
        if c not in LISTED_WHEN_USED or any(c in m.results for m in report.monthly_table)
    ]
    _write(
        paths[1],
        [
            "mes",
            *[c.value for c in categories],
            "isento",
            "prejuizo_comum",
            "prejuizo_day_trade",
            "prejuizo_fii",
            "irrf_deduzido",
            "imposto_devido",
            "darf",
        ],
        [
            [
                m.month,
                *[_brl(m.results.get(c, ZERO)) for c in categories],
                _brl(m.exempt),
                *[_brl(m.loss_balances[k]) for k in ("comum", "day_trade", "fii")],
                _brl(m.irrf_used),
                _brl(m.tax_due),
                _brl(m.darf.amount) if m.darf else "",
            ]
            for m in report.monthly_table
        ],
    )
    _write(paths[2], ["tipo", "valor"], [[k, _brl(v)] for k, v in report.exempt_income.items()])
    _write(paths[3], ["tipo", "valor"], [[k, _brl(v)] for k, v in report.exclusive_income.items()])
    return paths


def write_positions_csv(positions: Sequence[Position], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / POSITIONS_FILE
    _write(
        path,
        ["ticker", "classe", "quantidade", "preco_medio", "custo_total"],
        [
            [
                p.ticker,
                p.asset_class.value,
                _qty(p.quantity),
                _brl(p.average_price),
                _brl(p.total_cost),
            ]
            for p in positions
        ],
    )
    return path
