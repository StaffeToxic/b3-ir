"""SINACOR adapter, tested with fakes shaped like correpy's entities (no AGPL dependency)."""

import builtins
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

import pytest

from b3_ir.domain.models import Side
from b3_ir.errors import ParseError
from b3_ir.parsers.sinacor import INSTALL_HINT, notes_to_operations, parse_sinacor


class FakeType(Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass
class FakeSecurity:
    name: str
    ticker: str | None


@dataclass
class FakeTransaction:
    transaction_type: FakeType
    amount: Decimal
    unit_price: Decimal
    security: FakeSecurity


@dataclass
class FakeNote:
    reference_id: int
    reference_date: date
    settlement_fee: Decimal = Decimal(0)
    emoluments: Decimal = Decimal(0)
    irrf: Decimal = Decimal(0)
    transactions: list[FakeTransaction] = field(default_factory=list)


def trade(kind: FakeType, ticker: str | None, qty: str, price: str) -> FakeTransaction:
    return FakeTransaction(kind, Decimal(qty), Decimal(price), FakeSecurity(f"{ticker} ON", ticker))


def test_fees_and_irrf_follow_the_note() -> None:
    # Gross: buy 3,000 + sell 1,000 = 4,000; fees 2.00 + 0.40 = 2.40 -> 1.80 / 0.60.
    # Note IRRF 0.05 goes entirely to the only sale.
    note = FakeNote(
        123,
        date(2026, 3, 2),
        settlement_fee=Decimal("2.00"),
        emoluments=Decimal("0.40"),
        irrf=Decimal("0.05"),
        transactions=[
            trade(FakeType.BUY, "PETR4", "100", "30"),
            trade(FakeType.SELL, "VALE3", "10", "100"),
        ],
    )
    result = notes_to_operations([note], "nota.pdf", broker="XP")
    buy, sell = result.operations
    assert (buy.side, buy.costs, buy.irrf, buy.broker) == (Side.BUY, Decimal("1.8"), 0, "XP")
    assert (sell.side, sell.costs, sell.irrf) == (Side.SELL, Decimal("0.60"), Decimal("0.05"))
    assert sell.source == "nota.pdf#nota123"
    assert result.unsupported == []


def test_irrf_split_between_sales_by_value() -> None:
    note = FakeNote(
        1,
        date(2026, 3, 2),
        irrf=Decimal("0.04"),
        transactions=[
            trade(FakeType.SELL, "PETR4", "100", "30"),  # 3,000 -> 0.03
            trade(FakeType.SELL, "VALE3", "10", "100"),  # 1,000 -> 0.01
        ],
    )
    ops = notes_to_operations([note], "n.pdf").operations
    assert [op.irrf for op in ops] == [Decimal("0.03"), Decimal("0.01")]


def test_note_with_out_of_scope_item_is_refused_whole() -> None:
    note = FakeNote(
        7,
        date(2026, 3, 2),
        settlement_fee=Decimal("1"),
        transactions=[
            trade(FakeType.BUY, "PETR4", "100", "30"),
            trade(FakeType.BUY, "IMAB11", "10", "50"),  # fixed-income ETF: taxed at source
        ],
    )
    result = notes_to_operations([note], "n.pdf")
    assert result.operations == []
    assert any("IMAB11" in item for item in result.unsupported)
    assert any("ignorada inteira" in item for item in result.unsupported)


def test_missing_ticker_is_reported_not_guessed() -> None:
    note = FakeNote(8, date(2026, 3, 2), transactions=[trade(FakeType.BUY, None, "1", "1")])
    result = notes_to_operations([note], "n.pdf")
    assert result.operations == []
    assert "ticker não identificado" in result.unsupported[0]


def test_irrf_without_sales_is_an_error() -> None:
    note = FakeNote(
        9,
        date(2026, 3, 2),
        irrf=Decimal("0.01"),
        transactions=[trade(FakeType.BUY, "PETR4", "1", "1")],
    )
    with pytest.raises(ParseError, match="sem vendas"):
        notes_to_operations([note], "n.pdf")


def test_missing_extra_gives_install_hint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.startswith("correpy"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    pdf = tmp_path / "nota.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(ParseError) as exc:
        parse_sinacor(pdf)
    assert INSTALL_HINT in str(exc.value)


def test_unreadable_pdf_is_a_parse_error(tmp_path: Path) -> None:
    pytest.importorskip("correpy")
    pdf = tmp_path / "quebrado.pdf"
    pdf.write_bytes(b"isto nao e um pdf")
    with pytest.raises(ParseError, match="não reconhecida"):
        parse_sinacor(pdf)


@pytest.mark.parametrize(
    ("broker", "name", "correpy_ticker", "expected"),
    [
        # Trading names printed by different brokerages (correpy finds no ticker).
        ("XP", "BBSEGURIDADE ON NM", None, "BBSE3"),
        ("Clear", "FII HGLG PAX CI ER", None, "HGLG11"),
        ("Rico", "BR PARTNERS UNT N2", None, "BRBI11"),
        # correpy's regex invents a ticker from the name; the catalog must win.
        ("Inter", "FII CX RBRA2", "RBRA2", "CRFF11"),
        ("NuInvest", "CRIPTO20", "IPTO2", "CRPT11"),
        # Notes that print the ticker itself: correpy's ticker is the fallback.
        ("NuInvest", "BOVA11", "BOVA11", "BOVA11"),
    ],
)
def test_names_from_other_brokerages_resolve_via_catalog(
    broker: str, name: str, correpy_ticker: str | None, expected: str
) -> None:
    note = FakeNote(
        42,
        date(2026, 3, 2),
        settlement_fee=Decimal("1.00"),
        transactions=[
            FakeTransaction(
                FakeType.BUY, Decimal("10"), Decimal("20"), FakeSecurity(name, correpy_ticker)
            )
        ],
    )
    result = notes_to_operations([note], "nota.pdf", broker=broker)
    assert [op.ticker for op in result.operations] == [expected]
    assert result.operations[0].broker == broker
    assert result.unsupported == []


def test_unknown_name_warns_only_the_paper_name() -> None:
    # Ambiguous name: never guessed, and the warning carries only the printed name.
    note = FakeNote(
        8,
        date(2026, 3, 2),
        transactions=[
            FakeTransaction(
                FakeType.BUY, Decimal("1"), Decimal("1"), FakeSecurity("FII KINEA", None)
            )
        ],
    )
    result = notes_to_operations([note], "n.pdf")
    assert result.operations == []
    assert result.unsupported == ["n.pdf#nota8: ticker não identificado em 'FII KINEA'"]


def _synthetic_pdf(lines: Sequence[tuple[float, float, str]]) -> bytes:
    """Build a minimal PDF with a text layer, shaped like a SINACOR note."""
    stream = (
        "BT /F1 8 Tf\n"
        + "\n".join(f"1 0 0 1 {x} {y} Tm ({text}) Tj" for x, y, text in lines)
        + "\nET\n"
    ).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 601 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    pdf += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    pdf += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def test_synthetic_pdf_note_from_another_brokerage(tmp_path: Path) -> None:
    # Synthetic B3/SINACOR layout (as printed by XP, Clear, etc.) whose names include
    # two that correpy's ticker regex mangles, plus one it cannot resolve at all.
    pytest.importorskip("correpy")
    pdf = tmp_path / "xp" / "nota.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(
        _synthetic_pdf(
            [
                (20, 790, "XP INVESTIMENTOS CCTVM S/A"),
                (20, 775, "Nr. nota"),
                (20, 760, "12345  Data pregão 02/03/2026"),
                (400, 745, "C.I 123,45"),
                (20, 700, "Negócios realizados"),
                (20, 685, "Qtdade C/V Mercado Nome do Título Qtd Preço Valor Total"),
                (20, 670, "1 C BOVESPA BBSEGURIDADE ON NM 100 30,00 3.000,00 0"),
                (20, 655, "2 V BOVESPA FII CX RBRA2 10 100,00 1.000,00 0"),
                (20, 640, "3 C BOVESPA CRIPTO20 5 20,00 100,00 0"),
                (20, 625, "Resumo dos Negócios"),
                (20, 590, "Resumo Financeiro"),
                (20, 575, "Taxa de liquidação 1,00"),
                (20, 560, "Emolumentos 0,40"),
                (20, 545, "I.R.R.F 0,05"),
                (20, 530, "Líquido para 3.599,35"),
            ]
        )
    )
    result = parse_sinacor(pdf, broker="xp")
    assert [op.ticker for op in result.operations] == ["BBSE3", "CRFF11", "CRPT11"]
    assert [op.side for op in result.operations] == [Side.BUY, Side.SELL, Side.BUY]
    assert sum(op.costs for op in result.operations) == Decimal("1.40")
    assert sum(op.irrf for op in result.operations) == Decimal("0.05")
    assert all(op.broker == "xp" and op.source == "nota.pdf#nota12345" for op in result.operations)
    assert result.unsupported == []
