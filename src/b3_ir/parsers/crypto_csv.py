"""Manual CSV of crypto assets (specs/012-crypto-assets, FR-C01 to FR-C03)."""

from __future__ import annotations

import csv
from pathlib import Path

from b3_ir.domain.crypto import CryptoKind, CryptoPlace, CryptoRow
from b3_ir.errors import ParseError
from b3_ir.money import ZERO
from b3_ir.parsers.csv_ops import _date, _number, _plain, _read_text

REQUIRED_COLUMNS = ("data", "tipo", "ativo", "quantidade", "valor", "local")
OPTIONAL_COLUMNS = ("taxas", "novo_ativo", "nova_quantidade")

# Money has other rules: foreign currency in cash is not a crypto asset.
_CURRENCIES = {"BRL", "R$", "USD", "US$", "EUR"}


def parse_crypto_csv(path: Path) -> list[CryptoRow]:
    """Rows in the order of the file."""
    lines = _read_text(path).splitlines()
    delimiter = ";" if lines and ";" in lines[0] else ","
    # Strict: an unclosed quote would otherwise swallow the rows after it.
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    rows: list[CryptoRow] = []
    try:
        columns = _columns(path, next(reader, []))
        for line_no, cells in enumerate(reader, start=2):
            values = [cell.strip() for cell in cells]
            if not any(values):
                continue
            if any(v for i, v in enumerate(values) if i >= len(columns) or not columns[i]):
                raise ParseError(
                    path.name, f"linha {line_no}: mais valores que colunas no cabeçalho"
                )
            row = dict.fromkeys(columns, "") | dict(zip(columns, values, strict=False))
            try:
                rows.append(_row(row, f"{path.name}#linha{line_no}"))
            except (ValueError, ArithmeticError, TypeError) as exc:
                raise ParseError(path.name, f"linha {line_no}: {exc}") from exc
    except csv.Error as exc:
        raise ParseError(
            path.name, f"linha {reader.line_num}: aspas sem par ou campo grande demais ({exc})"
        ) from exc
    if not rows:
        raise ParseError(path.name, "nenhuma operação no arquivo")
    return rows


def _columns(path: Path, header: list[str]) -> list[str]:
    columns = [_plain(name.strip()) for name in header]
    named = [name for name in columns if name]
    if missing := [c for c in REQUIRED_COLUMNS if c not in named]:
        raise ParseError(path.name, f"colunas ausentes: {', '.join(missing)}")
    known = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)
    if unknown := [name for name in named if name not in known]:
        raise ParseError(
            path.name,
            f"colunas desconhecidas: {', '.join(unknown)}; as aceitas são {', '.join(known)}",
        )
    if repeated := sorted({name for name in named if named.count(name) > 1}):
        raise ParseError(path.name, f"colunas repetidas: {', '.join(repeated)}")
    return columns


def _kind(text: str) -> CryptoKind:
    try:
        return CryptoKind(_plain(text))
    except ValueError:
        raise ValueError(
            f"tipo não calculado: {text!r}; os aceitos são {', '.join(CryptoKind)}. Staking, "
            "mineração, airdrop, doação e pagamento com criptoativo têm outras regras"
        ) from None


def _place(text: str) -> CryptoPlace:
    try:
        return CryptoPlace(_plain(text))
    except ValueError:
        raise ValueError(
            f"local inválido: {text!r}; use brasil (instituição no Brasil), propria (carteira "
            "própria, sem intermediário) ou exterior (instituição no exterior)"
        ) from None


def _asset(text: str) -> str:
    name = text.upper()
    if name in _CURRENCIES:
        raise ValueError(
            f"{name} é moeda, não criptoativo; para receber em reais, use o tipo venda"
        )
    return name


def _row(row: dict[str, str], source: str) -> CryptoRow:
    kind = _kind(row["tipo"])
    fees = _number(row.get("taxas"), ZERO)
    if kind is CryptoKind.OPENING and fees != ZERO:
        raise ValueError("saldo_inicial não usa a coluna taxas; some-as ao valor")
    return CryptoRow(
        date=_date(row["data"]),
        kind=kind,
        asset=_asset(row["ativo"]),
        quantity=_number(row["quantidade"]),
        value=_number(row["valor"]),
        fees=fees,
        place=_place(row["local"]),
        source=source,
        new_asset=_asset(row.get("novo_ativo", "")),
        new_quantity=_number(row.get("nova_quantidade"), ZERO),
    )
