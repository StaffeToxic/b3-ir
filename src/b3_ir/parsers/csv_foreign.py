"""Manual CSV of investments abroad (specs/011-foreign-investments).

A format of its own: the columns have a currency, a country and exchange rates, which the
operations on B3 do not have.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from b3_ir.domain.foreign import INCOME, SPLITS, TRADES, ForeignKind, ForeignRow
from b3_ir.errors import ParseError
from b3_ir.money import ZERO
from b3_ir.parsers.csv_ops import _date, _number, _plain, _read_text

REQUIRED_COLUMNS = ("data", "tipo", "ativo", "moeda")
OPTIONAL_COLUMNS = (
    "quantidade",
    "preco",  # of one unit
    "valor",  # of the whole line
    "custos",
    "imposto",
    "pais",
    "abater",
    "liquidacao",
    "cotacao_venda",
    "cotacao_compra",
)
_YES_NO = {"": None, "sim": True, "nao": False}


def _used_columns(kind: ForeignKind) -> set[str]:
    if kind in TRADES:
        used = {"quantidade", "preco", "custos", "cotacao_venda"}
        if kind is ForeignKind.SELL:
            used |= {"imposto", "pais", "abater", "liquidacao", "cotacao_compra"}
    elif kind in INCOME:
        used = {"valor", "imposto", "pais", "abater", "cotacao_venda", "cotacao_compra"}
    elif kind in SPLITS:
        used = {"quantidade"}
    elif kind is ForeignKind.OPENING:
        used = {"quantidade", "valor"}
    else:
        used = {"valor"}
    return used


def _rate(row: dict[str, str], column: str) -> Decimal | None:
    text = row.get(column, "")
    return _number(text) if text else None


def _parse_row(row: dict[str, str], source: str) -> ForeignRow:
    try:
        kind = ForeignKind(_plain(row["tipo"]))
    except ValueError:
        names = ", ".join(ForeignKind)
        raise ValueError(f"tipo desconhecido: {row['tipo']!r}; use {names}") from None
    used = _used_columns(kind)
    if extra := [name for name in OPTIONAL_COLUMNS if row.get(name) and name not in used]:
        # Zeros exported by a spreadsheet say nothing; any other value would be lost.
        lost = [name for name in extra if row[name].strip("0,.")]
        if lost:
            raise ValueError(f"{kind} não usa a coluna {', '.join(lost)}; deixe-a vazia")
    quantity = _number(row.get("quantidade")) if "quantidade" in used else ZERO
    if kind in TRADES:
        amount = quantity * _number(row.get("preco"))
    else:
        amount = _number(row.get("valor")) if "valor" in used else ZERO
    answer = _plain(row.get("abater", ""))
    if answer not in _YES_NO:
        raise ValueError("a coluna abater aceita sim, nao ou vazio")
    return ForeignRow(
        date=_date(row["data"]),
        kind=kind,
        asset=row["ativo"].upper(),
        source=source,
        currency=row["moeda"].upper(),
        quantity=quantity,
        amount=amount,
        costs=_number(row.get("custos"), ZERO) if "custos" in used else ZERO,
        tax=_number(row.get("imposto"), ZERO) if "imposto" in used else ZERO,
        country=row.get("pais", ""),
        credit=_YES_NO[answer],
        received_on=_date(row["liquidacao"]) if row.get("liquidacao") else None,
        selling_rate=_rate(row, "cotacao_venda") if "cotacao_venda" in used else None,
        buying_rate=_rate(row, "cotacao_compra") if "cotacao_compra" in used else None,
    )


def _columns(path: Path, header: list[str]) -> list[str]:
    columns = [_plain(name.strip()) for name in header]
    named = [name for name in columns if name]
    if missing := [name for name in REQUIRED_COLUMNS if name not in named]:
        hint = "; este comando lê o CSV de investimentos no exterior, não o da B3"
        raise ParseError(
            path.name, f"colunas ausentes: {', '.join(missing)}{hint if 'ticker' in named else ''}"
        )
    known = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)
    if unknown := [name for name in named if name not in known]:
        raise ParseError(
            path.name,
            f"colunas desconhecidas: {', '.join(unknown)}; as aceitas são {', '.join(known)}",
        )
    if repeated := sorted({name for name in named if named.count(name) > 1}):
        raise ParseError(path.name, f"colunas repetidas: {', '.join(repeated)}")
    return columns


def parse_foreign_csv(path: Path) -> list[ForeignRow]:
    if path.suffix.lower() != ".csv":
        raise ParseError(path.name, "os investimentos no exterior são lidos de um arquivo CSV")
    if not path.is_file():
        raise ParseError(path.name, "arquivo não encontrado")
    lines = _read_text(path).splitlines()
    delimiter = ";" if lines and ";" in lines[0] else ","
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    rows: list[ForeignRow] = []
    try:
        columns = _columns(path, next(reader, []))
        for line_no, cells in enumerate(reader, start=2):
            values = [cell.strip() for cell in cells]
            if any(v for i, v in enumerate(values) if i >= len(columns) or not columns[i]):
                raise ParseError(
                    path.name, f"linha {line_no}: mais valores que colunas no cabeçalho"
                )
            row = dict.fromkeys(columns, "") | dict(zip(columns, values, strict=False))
            if not any(row.values()):
                continue
            try:
                rows.append(_parse_row(row, f"{path.name}#linha{line_no}"))
            except (ValueError, ArithmeticError) as exc:
                raise ParseError(path.name, f"linha {line_no}: {exc}") from exc
    except csv.Error as exc:
        raise ParseError(path.name, f"linha {reader.line_num}: aspas sem par ({exc})") from exc
    return rows
