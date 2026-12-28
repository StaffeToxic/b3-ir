"""Build the browser version of b3-ir: static files that run it with Pyodide.

usage: python browser/build.py OUT [--cache DIR] [--wheel B3_IR_WHEEL]

Every third-party file is downloaded from its official source and must match the SHA-256
below. Upgrading one means changing its URL and hash here, on purpose, in a reviewed commit.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
REPO_URL = "https://github.com/StaffeToxic/b3-ir"
PYPI = "https://files.pythonhosted.org/packages/"

# The newest PyMuPDF for the browser needs Python 3.13, which is Pyodide 0.29.
PYODIDE = (
    "https://github.com/pyodide/pyodide/releases/download/0.29.5/pyodide-core-0.29.5.tar.bz2",
    "ab08aafc11a3c9a0fe73825eb2cec78bda9464348dd17414e7ec0132ef3451e8",
)
PYODIDE_FILES = (
    "pyodide.mjs",
    "pyodide.asm.js",
    "pyodide.asm.wasm",
    "python_stdlib.zip",
    "pyodide-lock.json",
)
WHEELS = (
    (
        PYPI + "c0/da/977ded879c29cbd04de313843e76868e6e13408a94ed6b987245dc7c8506/"
        "openpyxl-3.1.5-py2.py3-none-any.whl",
        "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
    ),
    (
        PYPI + "c1/8b/5fe2cc11fee489817272089c4203e679c63b570a5aaeb18d852ae3cbba6a/"
        "et_xmlfile-2.0.0-py3-none-any.whl",
        "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa",
    ),
    (
        PYPI + "c7/90/5cb541276789134c3e6b82057f4ad2e75abc3796fd4eff981e68f553481b/"
        "correpy-0.6.0-py3-none-any.whl",
        "066b01eb5a41ecd433cfd1af346ada29294b5bafa736592fbe3c2567fc0b2e0f",
    ),
    (
        PYPI + "58/8c/d897dcd32a25b58186c968b15ce4324ca029e9d96460de12325314e390be/"
        "pymupdf-1.28.2-cp313-abi3-pyemscripten_2025_0_wasm32.whl",
        "2e1b574c0fd2cb238021033fd3c0f9c4388816638df064e4bfb56d9d81736dc8",
    ),
)

LICENSES = """O b3-ir é software livre sob a licença MIT. Esta versão para navegador inclui o
PyMuPDF, licenciado sob a AGPL-3.0; por isso, como obra combinada, é distribuída sob os
termos da AGPL-3.0.

Código-fonte desta versão: {source}

Componentes:
- Pyodide 0.29.5 (MPL-2.0), com o Python 3.13 (PSF-2.0): https://github.com/pyodide/pyodide
- PyMuPDF 1.28.2 (AGPL-3.0): https://github.com/pymupdf/PyMuPDF
- correpy 0.6.0 (Apache-2.0): https://github.com/thiagosalvatore/correpy
- openpyxl 3.1.5 (MIT): https://foss.heptapod.net/openpyxl/openpyxl
- et_xmlfile 2.0.0 (MIT): https://foss.heptapod.net/openpyxl/et_xmlfile
- Cotações PTAX do Banco Central do Brasil (ODbL-1.0): https://dadosabertos.bcb.gov.br/
  Licença: https://opendatacommons.org/licenses/odbl/1-0/
"""


PRIVACY = """<strong>Privacidade:</strong> esta página baixa só o próprio programa. Antes de
  ler seus arquivos, ela bloqueia a própria conexão, e o cálculo roda aqui no navegador. O
  GitHub, que hospeda o site, vê o endereço IP de quem o abre, nunca os arquivos.<br>
  """


# The day the guides were last compared with the law and the manual of the return.
CHECKED = "26/12/2026"
SITE = "https://staffetoxic.github.io/b3-ir/"
DESCRIPTION = (
    "Calcule o imposto de renda da bolsa com suas notas de corretagem e extratos da B3: preço "
    "médio, DARF e declaração anual. Gratuito, e seus arquivos não saem do computador."
)


def guide_texts() -> dict[str, tuple[str, str, str]]:
    """Name of each guide, with its title, its answer in one paragraph and its body."""
    texts = {}
    for path in sorted((HERE / "guides").glob("*.html")):
        if path.name == "page.html":
            continue
        body = path.read_text(encoding="utf-8")
        found = re.match(r'<h1>([^<]+)</h1>\n<p class="answer">([^<"]+)</p>\n', body)
        if not found:
            raise SystemExit(f"{path.name} must start with a title and its answer")
        texts[path.stem] = (found[1], found[2], body)
    return texts


def guide_pages() -> dict[str, str]:
    template = (HERE / "guides" / "page.html").read_text(encoding="utf-8")
    texts = guide_texts()
    pages = {}
    for name, (title, summary, body) in texts.items():
        others = "\n".join(
            f'<li><a href="{other}.html">{texts[other][0]}</a></li>'
            for other in texts
            if other != name
        )
        page = template
        for mark, value in (
            ("__TITLE__", title),
            ("__SUMMARY__", summary),
            ("__URL__", f"{SITE}guias/{name}.html"),
            ("__BODY__", body),
            ("__OTHERS__", others),
            ("__CHECKED__", CHECKED),
        ):
            page = swap(page, mark, value)
        pages[f"guias/{name}.html"] = page
    return pages


def guide_section() -> str:
    # Another tab: leaving this one would lose the results.
    cards = "\n".join(
        f'      <a class="step" href="guias/{name}.html" target="_blank" rel="noopener" '
        f'style="color:inherit;text-decoration:none"><h4>{title}</h4><p>{summary}</p></a>'
        for name, (title, summary, _) in guide_texts().items()
    )
    return f"""  <section class="how" id="guias">
    <h2>Guias curtos</h2>
    <p class="lead">Respostas diretas, com a fonte oficial de cada uma.</p>
    <div class="steps">
{cards}
    </div>
  </section>
</main>"""


def fetch(url: str, sha256: str, cache: Path) -> Path:
    target = cache / url.rpartition("/")[2]
    if not target.exists():
        print("downloading", target.name)
        with urllib.request.urlopen(url, timeout=120) as response:
            content = response.read()
    else:
        content = target.read_bytes()
    found = hashlib.sha256(content).hexdigest()
    if found != sha256:
        raise SystemExit(f"{target.name}: SHA-256 {found}, expected {sha256}")
    target.write_bytes(content)
    return target


def integrity(content: bytes) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(content).digest()).decode()


def swap(text: str, old: str, new: str) -> str:
    """Replace exactly one occurrence: a page that changed must fail the build."""
    if text.count(old) != 1:
        raise SystemExit(f"expected once in index.html, found {text.count(old)}: {old!r}")
    return text.replace(old, new)


def build_page(source: str) -> str:
    page = (REPO / "src/b3_ir/web/static/index.html").read_text(encoding="utf-8")
    if page.count("<script>") != 1:
        raise SystemExit("expected one inline script in index.html")
    inline = page.partition("<script>")[2].partition("</script>")[0]
    script = integrity(inline.encode())
    policy = (
        f"default-src 'none'; script-src 'self' 'wasm-unsafe-eval' '{script}'; "
        "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; worker-src 'self'; "
        "form-action 'none'; base-uri 'none'"
    )
    page = swap(
        page,
        '<meta charset="utf-8">',
        '<meta charset="utf-8">\n'
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">\n'
        '<meta name="referrer" content="no-referrer">\n'
        f'<meta name="description" content="{DESCRIPTION}">\n'
        f'<link rel="canonical" href="{SITE}">',
    )
    page = swap(page, "</main>", guide_section())
    page = swap(
        page,
        '<a href="#privacidade" class="opt">Privacidade</a>',
        '<a href="#guias">Guias</a>\n  <a href="#privacidade" class="opt">Privacidade</a>',
    )
    page = swap(
        page,
        "extratos de Negociação e Movimentação da Área do Investidor da B3, ou o CSV manual.</p>",
        "extratos de Negociação e Movimentação da Área do Investidor da B3, ou o CSV manual. "
        '<a href="guias/como-baixar-extratos-b3.html" target="_blank" rel="noopener" '
        'style="color:var(--accent)">'
        "Como baixar os extratos</a></p>",
    )
    page = swap(page, "</body>", '<script type="module" src="runtime.mjs"></script>\n</body>')
    return swap(
        page,
        "b3-ir · software livre (MIT) · os arquivos",
        f'{PRIVACY}b3-ir · <a href="{html.escape(source)}">código-fonte</a> · '
        '<a href="licencas.txt">licenças</a> · os arquivos',
    )


def license_texts(wheels: list[Path], source: str) -> str:
    parts = [LICENSES.format(source=source), (REPO / "LICENSE").read_text(encoding="utf-8")]
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                if ".dist-info/" in name and re.search(r"/(LICEN[CS]E|COPYING)[^/]*$", name):
                    parts.append(f"{name}\n\n{archive.read(name).decode('utf-8', 'replace')}")
    return ("\n\n" + "=" * 78 + "\n\n").join(parts)


def build_wheel(folder: Path) -> Path:
    command = [
        sys.executable,
        "-m",
        "pip",
        "wheel",
        "--no-deps",
        "-q",
        "-w",
        str(folder),
        str(REPO),
    ]
    subprocess.run(command, check=True)
    return next(folder.glob("b3_ir-*.whl"))


def commit() -> str:
    command = ["git", "-C", str(REPO), "rev-parse", "HEAD"]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def build(out: Path, cache: Path, own_wheel: Path) -> None:
    source = f"{REPO_URL}/tree/{commit()}"
    cache.mkdir(parents=True, exist_ok=True)
    (out / "pyodide").mkdir(parents=True)
    (out / "wheels").mkdir()

    with tarfile.open(fetch(*PYODIDE, cache)) as archive:
        for name in PYODIDE_FILES:
            member = archive.extractfile(f"pyodide/{name}")
            assert member is not None
            (out / "pyodide" / name).write_bytes(member.read())
    wheels = [own_wheel, *(fetch(url, sha256, cache) for url, sha256 in WHEELS)]
    for wheel in wheels:
        shutil.copy(wheel, out / "wheels" / wheel.name)

    def write(name: str, text: str) -> None:
        (out / name).write_text(text, encoding="utf-8", newline="\n")

    write("index.html", build_page(source))
    (out / "guias").mkdir()
    pages = guide_pages()
    for name, page in pages.items():
        write(name, page)
    addresses = "\n".join(f"<url><loc>{SITE}{name}</loc></url>" for name in ("", *pages))
    write(
        "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{addresses}\n</urlset>\n',
    )
    write("licencas.txt", license_texts(wheels, source))
    write("runtime.mjs", (HERE / "runtime.mjs").read_text(encoding="utf-8"))
    write("wheels.json", json.dumps([wheel.name for wheel in wheels]))
    hashes = {
        path.relative_to(out).as_posix(): integrity(path.read_bytes())
        for path in sorted(out.rglob("*"))
        if path.is_file()
    }
    listing = json.dumps(hashes, indent=1)
    worker = (HERE / "sw.js").read_text(encoding="utf-8")
    worker = worker.replace("__VERSION__", hashlib.sha256(listing.encode()).hexdigest()[:16])
    write("sw.js", worker.replace("__FILES__", listing))
    # Proves to Google Search Console who owns the site; visitors do not need it offline.
    for proof in HERE.glob("google*.html"):
        shutil.copy(proof, out / proof.name)
    size = sum(path.stat().st_size for path in out.rglob("*") if path.is_file())
    print(f"{out}: {size / 1e6:.1f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--cache", type=Path, default=REPO / "build" / "browser-cache")
    parser.add_argument("--wheel", type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit(f"{args.out} already exists")
    with tempfile.TemporaryDirectory() as tmp:
        build(args.out, args.cache, args.wheel or build_wheel(Path(tmp)))


if __name__ == "__main__":
    main()
