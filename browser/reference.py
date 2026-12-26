"""Write synthetic files and what the installed b3-ir answers for them, for test.mjs.

usage: python browser/reference.py OUT
"""

from __future__ import annotations

import base64
import json
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from tests.unit.note_pdf import note_pdf  # noqa: E402

from b3_ir.web.api import answer  # noqa: E402

TRADES = [
    "Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
    "Código de Negociação", "Quantidade", "Preço", "Valor",
]  # fmt: skip


def statement(path: Path) -> None:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(TRADES)
    for month in range(1, 13):
        for ticker, price in (("PETR4", 30.1), ("HGLG11", 160.33), ("BOVA11", 120.07)):
            for side, day, extra in (("Compra", 5, 0), ("Venda", 20, 1.13)):
                value = price + month / 7 + extra
                row = [f"{day:02d}/{month:02d}/2025", side, "Mercado à Vista", "-", "XP", ticker]
                sheet.append([*row, 90 + month, round(value, 2), None])
    book.save(path)


def main(out: Path) -> None:
    out.mkdir(parents=True)
    (out / "example.csv").write_bytes((REPO / "examples" / "operacoes.csv").read_bytes())
    crypto = REPO / "examples" / "criptoativos.csv"
    (out / "crypto.csv").write_bytes(crypto.read_bytes())
    (out / "foreign.csv").write_bytes((REPO / "examples" / "exterior.csv").read_bytes())
    statement(out / "statement.xlsx")
    (out / "note.pdf").write_bytes(
        note_pdf(
            ["1 C BOVESPA BBSEGURIDADE ON NM 100 30,00 3.000,00 D"],
            [
                "Taxa de liquidação 1,00",
                "Emolumentos 0,40",
                "Corretagem 4,90",
                "Líquido para 04/03/2026 3.006,30 D",
            ],
        )
    )
    (out / "misread.pdf").write_bytes(
        note_pdf(
            ["1 C BOVESPA BBSEGURIDADE ON NM 100 30,00 3.000,00 D"],
            ["Taxa de liquidação 1,00", "Líquido para 04/03/2026 3.999,00 D"],
        )
    )
    (out / "broken.csv").write_text("data;tipo\n", encoding="utf-8")
    today = datetime.now().astimezone().date()
    sale = {"vendas": [{"ticker": "ITSA4", "quantidade": "10", "preco": "14,00"}]}
    cases: dict[str, object] = {}
    for path in sorted(out.iterdir()):
        file = {"caminho": path.name, "base64": base64.b64encode(path.read_bytes()).decode()}
        body: dict[str, object] = {"arquivos": [file], "aceite_termo": True}
        requests = {"analisar": body}
        if path.name == "example.csv":
            requests["simular"] = {**body, "cenarios": [sale]}
            amounts = {"outros_rendimentos": "900000", "imposto_ajuste": "20.000,00"}
            requests["minimo"] = {**body, "ano": 2026, "valores": amounts}
        for route, request in requests.items():
            reply = answer(route, json.dumps(request).encode(), today)
            cases[f"{route} {path.name}"] = {
                "route": route,
                "request": request,
                "status": int(reply.status),
                "answer": json.loads(reply.content),
            }
    (out / "reference.json").write_text(json.dumps(cases), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
