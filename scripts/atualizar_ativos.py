"""Build src/b3_ir/data/ativos.csv from B3's COTAHIST quotes and official fund lists.

COTAHIST is B3's public fixed-width file of daily quotes. Each spot-market line
(TPMERC 010) carries the ticker (CODNEG), the BDI code, the trading name (NOMRES)
and the specification (ESPECI), which is exactly what brokerage notes print
instead of the ticker ("BBSEGURIDADE ON NM" -> BBSE3).

The BDI code alone does not tell how a fund is taxed: BDI 14 mixes ETFs with Fiagro,
FI-Infra, FIP and FIDC. The class of a fund comes from B3's own lists of listed funds;
for funds no longer listed, from the fund type printed in the trading name. Classes
b3-ir does not compute (see REFUSED in catalog.py) are kept in the file so that they
are refused with a reason instead of being taken for another class.

Dev tool (network). Usage:
    python scripts/atualizar_ativos.py 2022 2023 2024 2025 2026
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{year}.ZIP"
FUNDS_URL = (
    "https://sistemaswebb3-listados.b3.com.br/fundsListedProxy/Search/GetListFunds/{payload}"
)
OUT = Path(__file__).resolve().parents[1] / "src" / "b3_ir" / "data" / "ativos.csv"

STOCK_BDI = {"02", "07", "08"}
FII_BDI = "12"
FUND_BDI = "14"
# B3 fund type -> class. A fund in two lists takes the later (more specific) one.
FUND_TYPES = {
    "FII": "fii",
    "ETF": "etf",
    "ETF-CRIPTO": "etf",
    "ETF-FII": "etf_fii",
    "ETF-RF": "etf_rf",
    "FIAGRO": "fiagro",
    "FIAGRO-FII": "fiagro",
    "FIAGRO-FIP": "fiagro",
    "FI-INFRA": "fi_infra",
    "FIP": "fip",
    "FIDC": "fidc",
}
# Trading names of funds that left the lists. Order matters: "FIAGRO" before "FI ".
NAME_CLASSES = (
    (re.compile(r"^(FIAGRO|FI AGRO)"), "fiagro"),
    (re.compile(r"^FIP "), "fip"),
    (re.compile(r"^FIDC"), "fidc"),
    (re.compile(r"INFRA|^(FI|FIC|FIRF|FIM|FIA|FDC|ISENTO|FISET|FINAM|FINOR|FUNDES)\b"), "outro"),
)

Row = tuple[str, str, str, str]  # (ticker, class, trading name, specification)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=600) as response:
        data: bytes = response.read()
    return data


def listed_funds() -> dict[str, str]:
    """Four-letter code -> class, from B3's lists of funds currently listed."""
    classes: dict[str, str] = {}
    for fund_type, asset_class in FUND_TYPES.items():
        page, total = 1, 1
        while page <= total:
            query = {
                "language": "pt-br",
                "typeFund": fund_type,
                "pageNumber": page,
                "pageSize": 120,
            }
            payload = base64.b64encode(json.dumps(query).encode()).decode()
            answer = json.loads(fetch(FUNDS_URL.format(payload=payload)))
            classes.update({fund["acronym"]: asset_class for fund in answer["results"]})
            total = answer["page"]["totalPages"]
            page += 1
    return classes


def class_of(ticker: str, bdi: str, name: str, spec: str, funds: dict[str, str]) -> str | None:
    """Class of a spot-market line, or None when the line is not an asset we list."""
    if spec.startswith("DR"):
        return "bdr"
    is_fund_code = len(ticker) > 4 and ticker[4:].startswith("1") and len(ticker) >= 6
    if bdi in STOCK_BDI:
        return "acao"
    if is_fund_code and ticker[:4] in funds:
        return funds[ticker[:4]]
    if bdi not in {FII_BDI, FUND_BDI}:
        return None
    if spec.startswith("FID"):
        return "fidc"
    if spec.startswith("TPR"):
        return "outro"
    for pattern, asset_class in NAME_CLASSES:
        if pattern.search(name):
            return asset_class
    return "fii" if bdi == FII_BDI else "etf"


def read_lines(zipped: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        name = archive.namelist()[0]
        return archive.read(name).decode("latin-1").splitlines()


def collect(lines: list[str], rows: dict[Row, str], funds: dict[str, str]) -> None:
    """Record every (ticker, class, name, specification) seen, with its last quote date.

    Trading names change over time and old notes print old names, so every
    combination is kept, not only the latest one.
    """
    for line in lines:
        if not line.startswith("01") or line[24:27] != "010":
            continue
        ticker = line[12:24].strip()
        if ticker.endswith("F"):  # fractional lot of another line
            continue
        name = line[27:39].strip()
        spec = " ".join(line[39:49].split())
        asset_class = class_of(ticker, line[10:12], name, spec, funds)
        if asset_class is None:
            continue
        key = (ticker, asset_class, name, spec)
        day = line[2:10]
        if rows.get(key, "") < day:
            rows[key] = day


def write(rows: dict[Row, str], out: Path = OUT) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(["ticker", "classe", "nome_pregao", "especificacao", "ultima_cotacao"])
        for key in sorted(rows):
            day = rows[key]
            writer.writerow([*key, f"{day[:4]}-{day[4:6]}-{day[6:]}" if day else ""])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("anos", nargs="+", type=int)
    args = parser.parse_args()
    funds = listed_funds()
    print(f"{len(funds)} fundos nas listas da B3")
    rows: dict[Row, str] = {}
    for year in sorted(args.anos):
        collect(read_lines(fetch(URL.format(year=year))), rows, funds)
        print(f"{year}: {len(rows)} combinações acumuladas", flush=True)
    # Some listed funds (fixed-income ETFs above all) have no spot-market line in COTAHIST.
    # Without a row here their "*11" ticker would be taken for an FII.
    quoted = {row[0] for row in rows}
    for code, asset_class in funds.items():
        if f"{code}11" not in quoted:
            rows[(f"{code}11", asset_class, "", "")] = ""
    write(rows)
    print(f"{OUT}: {len(rows)} linhas")


if __name__ == "__main__":
    main()
