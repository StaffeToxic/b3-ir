"""Files for the images of the README: invented operations, and the frames put into a GIF.

usage: python browser/readme_images.py files OUT
       python browser/readme_images.py gif FRAMES OUT.gif     (needs Pillow)
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from openpyxl import Workbook

OPERATIONS = """\
data;tipo;ticker;quantidade;preco;custos;irrf
2025-02-10;compra;ITSA4;2500;10,00;5,00;
2025-03-12;compra;BOVA11;50;118,00;2,00;
2025-04-08;compra;HGLG11;60;160,00;6,00;
2025-06-16;compra;PETR4;1000;30,00;10,00;
2025-11-18;venda;PETR4;700;29,00;4,00;1,01
2026-02-11;venda;ITSA4;1000;12,00;2,00;0,60
2026-04-15;venda;PETR4;300;38,00;3,00;0,57
2026-05-20;compra;VALE3;500;60,00;5,00;
2026-05-20;venda;VALE3;500;62,50;5,00;12,40
2026-06-10;compra;VALE3;300;60,00;4,00;
2026-07-14;venda;HGLG11;20;178,00;2,00;0,18
2026-08-05;futuro_ajuste;WDOU26;;-180,00;1,50;
2026-08-06;futuro_ajuste;WDOU26;;420,00;1,50;
2026-08-07;futuro_encerramento;WDOU26;;960,00;1,50;0,06
2026-09-17;venda;VALE3;300;69,00;4,00;1,04
2026-11-12;venda;BOVA11;50;139,00;2,00;0,35
2026-06-30;darf_pago;2026-05;;234,43;;
2026-08-31;darf_pago;2026-07;;71,02;;
"""
CRYPTO = """\
data;tipo;ativo;quantidade;valor;taxas;local;novo_ativo;nova_quantidade
2026-01-14;compra;BTC;0,20;60000,00;120,00;brasil;;
2026-03-10;venda;BTC;0,05;18000,00;36,00;brasil;;
2026-08-19;troca;BTC;0,04;14000,00;0;brasil;ETH;0,8
2026-11-10;venda;BTC;0,10;38000,00;76,00;brasil;;
"""
FOREIGN = """\
data;tipo;ativo;quantidade;preco;valor;moeda;imposto;pais;liquidacao
2025-05-14;compra;AAPL;10;210,00;;USD;;;
2025-08-13;compra;VOO;4;590,00;;USD;;;
2026-05-14;dividendo;AAPL;;;2,60;USD;0,78;Estados Unidos;
2026-08-12;venda;AAPL;4;260,00;;USD;;;2026-08-13
"""
MOVEMENT = (
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
)
INCOME = [
    ("Dividendo", "ITSA4 - ITAUSA S.A.", 1500, {3: 0.21, 6: 0.16, 9: 0.12}),
    ("Juros Sobre Capital Próprio", "ITSA4 - ITAUSA S.A.", 1500, {4: 0.065, 8: 0.08}),
    ("Rendimento", "HGLG11 - CSHG LOGISTICA FII", 60, dict.fromkeys(range(1, 7), 1.1)),
    ("Rendimento", "HGLG11 - CSHG LOGISTICA FII", 40, dict.fromkeys(range(7, 13), 1.1)),
]


def files(out: Path) -> None:
    out.mkdir(parents=True)
    for name, text in (("operacoes", OPERATIONS), ("cripto", CRYPTO), ("exterior", FOREIGN)):
        (out / f"{name}.csv").write_text(text, encoding="utf-8")
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(MOVEMENT)
    for kind, product, quantity, months in INCOME:
        for month, each in months.items():
            value = round(quantity * each, 2)
            row = ["Credito", f"15/{month:02d}/2026", kind, product, "CORRETORA"]
            sheet.append([*row, quantity, each, value])
    book.save(out / "movimentacao.xlsx")


def gif(frames: Path, out: Path) -> None:
    from PIL import Image

    times = json.loads((frames / "frames.json").read_text(encoding="utf-8"))
    frames_rgb = [Image.open(frames / name).convert("RGB") for name, _ in times]
    # One palette for all frames. Rare colours count more than their area (chart bars, labels).
    seen: Counter[tuple[int, int, int]] = Counter()
    for image in frames_rgb:
        seen.update({colour: count for count, colour in image.getcolors(1 << 24)})
    sample = [c for c, count in seen.items() if count > 50 for _ in range(int(count**0.4))]
    strip = Image.new("RGB", (len(sample), 1))
    strip.putdata(sample)
    palette = strip.quantize(255)
    images = [i.quantize(palette=palette, dither=Image.Dither.NONE) for i in frames_rgb]
    images[0].save(
        out, save_all=True, append_images=images[1:], duration=[ms for _, ms in times], loop=0
    )
    print(out, len(images), "frames", f"{out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    command, *paths = sys.argv[1:]
    if command == "files":
        files(Path(paths[0]))
    else:
        gif(Path(paths[0]), Path(paths[1]))
