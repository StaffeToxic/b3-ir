"""Build src/b3_ir/data/selic.csv from the Banco Central's SGS series 4390.

Series 4390 is the Selic rate accumulated in each month, in percent. The month in
progress is published with a partial value, so it is always left out.

In the first days of a month the previous one may still be partial too. Before committing,
compare the last line with "Última Selic disponível" in Sicalc:
https://sicalc.receita.fazenda.gov.br/sicalc/selic/consulta

Dev tool (network). Usage:
    python scripts/atualizar_selic.py
"""

from __future__ import annotations

import csv
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

URL = (
    "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados"
    "?formato=json&dataInicial=01/01/{first}&dataFinal=31/12/{last}"
)
OUT = Path(__file__).resolve().parents[1] / "src" / "b3_ir" / "data" / "selic.csv"
FIRST_YEAR = 2005  # the tax rules in rules.py start here
BRASILIA = timezone(timedelta(hours=-3))


def fetch(first: int, last: int) -> list[dict[str, str]]:
    request = urllib.request.Request(
        URL.format(first=first, last=last), headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        rows: list[dict[str, str]] = json.load(response)
    return rows


def closed_months(rows: list[dict[str, str]], current: str) -> dict[str, str]:
    """Month -> rate for every month before ``current``; refuses a series with gaps."""
    rates: dict[str, str] = {}
    for row in rows:
        _, month, year = row["data"].split("/")
        if f"{year}-{month}" < current:
            rates[f"{year}-{month}"] = f"{Decimal(row['valor']):.2f}"
    year, month = map(int, current.split("-"))
    expected = [
        f"{index // 12:04d}-{index % 12 + 1:02d}"
        for index in range(FIRST_YEAR * 12, year * 12 + month - 1)
    ]
    if sorted(rates) != expected:
        raise SystemExit(f"série incompleta: faltam {sorted(set(expected) - set(rates))}")
    return rates


def main() -> None:
    today = datetime.now(BRASILIA)
    rates = closed_months(fetch(FIRST_YEAR, today.year), f"{today:%Y-%m}")
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(["month", "rate"])
        writer.writerows(sorted(rates.items()))
    last = max(rates)
    print(f"{OUT}: {len(rates)} meses, último {last} = {rates[last]}%")


if __name__ == "__main__":
    main()
