"""Build src/b3_ir/data/ptax.csv from the Banco Central's PTAX service (Olinda).

One row per currency and business day with the closing bulletin: the buying rate converts
the tax paid abroad, the selling rate everything else (Lei 14.754/2023, arts. 4º, § 2º, and
15). Days without a closing bulletin are not in the file and are never filled in.

Data: Banco Central do Brasil, "Taxas de Câmbio - todos os boletins diários", under the Open
Database License (ODbL), https://dadosabertos.bcb.gov.br/.

Dev tool (network). Usage:
    python scripts/atualizar_ptax.py
"""

from __future__ import annotations

import csv
import json
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
    "dataFinalCotacao=@dataFinalCotacao)?@moeda='{currency}'&@dataInicial='01-01-{year}'"
    "&@dataFinalCotacao='12-31-{year}'&$format=json"
)
OUT = Path(__file__).resolve().parents[1] / "src" / "b3_ir" / "data" / "ptax.csv"
CURRENCIES = ("USD", "EUR", "GBP")
FIRST_YEAR = 2024  # Lei 14.754/2023, art. 47, II
LONGEST_GAP = timedelta(days=6)  # Carnival and New Year, with a weekend
BRASILIA = timezone(timedelta(hours=-3))

Row = tuple[str, str, str, str]


def fetch(currency: str, year: int) -> list[dict[str, object]]:
    request = urllib.request.Request(
        URL.format(currency=currency, year=year), headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        # Decimal, never float: these numbers go into the file as published.
        rows: list[dict[str, object]] = json.load(response, parse_float=Decimal)["value"]
    return rows


def closing_rows(currency: str, bulletins: list[dict[str, object]]) -> list[Row]:
    """The closing bulletin of each day; refuses days with conflicting rates."""
    rows: dict[str, Row] = {}
    for item in bulletins:
        if not str(item["tipoBoletim"]).startswith("Fechamento"):
            continue
        day = str(item["dataHoraCotacao"])[:10]
        buying, selling = Decimal(str(item["cotacaoCompra"])), Decimal(str(item["cotacaoVenda"]))
        row = (currency, day, f"{buying:.4f}", f"{selling:.4f}")
        # 2025-04-23 was published twice with the same rates; different ones need a person.
        if rows.get(day, row) != row or not 0 < buying <= selling:
            raise SystemExit(f"cotação inesperada: {currency} {day} {buying} {selling}")
        rows[day] = row
    return [rows[day] for day in sorted(rows)]


def check_gaps(rows: list[Row]) -> None:
    days = [date.fromisoformat(row[1]) for row in rows]
    for earlier, later in pairwise(days):
        if later - earlier > LONGEST_GAP:
            raise SystemExit(f"faltam cotações: {rows[0][0]} entre {earlier} e {later}")


def main() -> None:
    today = datetime.now(BRASILIA).date()
    table: list[Row] = []
    for currency in CURRENCIES:
        rows: list[Row] = []
        for year in range(FIRST_YEAR, today.year + 1):
            rows += closing_rows(currency, fetch(currency, year))
        check_gaps(rows)
        print(f"{currency}: {len(rows)} dias, de {rows[0][1]} a {rows[-1][1]}")
        table += rows
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(["currency", "date", "buying", "selling"])
        writer.writerows(table)


if __name__ == "__main__":
    main()
