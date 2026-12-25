"""Synthetic PDF notes with a text layer, laid out as correpy expects. No real data."""

from collections.abc import Sequence

HEADER = (
    (20.0, 790.0, "XP INVESTIMENTOS CCTVM S/A"),
    (20.0, 775.0, "Nr. nota"),
    (20.0, 760.0, "12345  Data pregão 02/03/2026"),
    (400.0, 745.0, "C.I 123,45"),
    (20.0, 700.0, "Negócios realizados"),
    (20.0, 685.0, "Qtdade C/V Mercado Nome do Título Qtd Preço Valor Total"),
)


def pdf_page(lines: Sequence[tuple[float, float, str]]) -> bytes:
    """One page with each text at its (x, y)."""
    stream = (
        "BT /F1 8 Tf\n"
        + "\n".join(f"1 0 0 1 {x} {y} Tm ({_escape(text)}) Tj" for x, y, text in lines)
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


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def note_pdf(trades: Sequence[str], summary: Sequence[str]) -> bytes:
    """A one-page note: ``trades`` lines, then ``summary`` lines (fees and totals)."""
    lines = list(HEADER)
    y = 670.0
    for text in (*trades, "Resumo dos Negócios", "Resumo Financeiro", *summary):
        lines.append((20.0, y, text))
        y -= 15
    return pdf_page(lines)
