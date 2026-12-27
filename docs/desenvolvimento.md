# Desenvolvimento

## Instalação

```bash
git clone https://github.com/StaffeToxic/b3-ir.git
cd b3-ir
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pip install -e ".[pdf]"          # opcional: leitura de notas em PDF
```

## Arquitetura

```text
src/b3_ir/
├── domain/      núcleo puro, sem I/O: modelos, classificação, preço médio, apuração
├── parsers/     entradas: CSV manual, notas SINACOR (PDF), extratos da B3 (XLSX), deduplicação
├── data/        tabela de ativos gerada do COTAHIST da B3
├── catalog.py   nome de pregão → ticker → classe
├── report/      saídas em texto, JSON, CSV, HTML e pacote ZIP
├── overview.py  visão de cada ano: gráficos, DARFs, guia e conferência (CLI e web)
├── inputs.py    leitura e unificação de todas as entradas (CLI e web)
├── own_files.py arquivos de cripto e exterior, reconhecidos pelo cabeçalho (CLI e web)
├── web/         interface local: servidor só em 127.0.0.1, página única e api.py, que responde
│                aos pedidos da página (também na versão para navegador)
├── rules.py     registro único de regras fiscais com fonte legal
└── cli.py       comando b3-ir
```

Testes de arquitetura garantem que o domínio não faz I/O, não acessa a rede e não
usa `float`.

## Versão para navegador

[`browser/`](../browser/) monta um site estático que roda este mesmo pacote dentro da página,
com o [Pyodide](https://pyodide.org). Antes de ler qualquer arquivo, a página bloqueia a
própria conexão. As decisões estão em
[`specs/005-browser-version`](../specs/005-browser-version/spec.md).

```bash
python browser/build.py build/site            # baixa os componentes, conferindo o SHA-256
python browser/reference.py build/reference   # respostas do programa instalado (extra pdf)
cd browser && npm ci --ignore-scripts && cd ..
node browser/test.mjs build/site build/reference   # Node 22+ e Chrome
```

As imagens do README saem do site montado, com dados inventados:

```bash
python browser/readme_images.py files build/demo
node browser/readme_images.mjs build/site build/demo docs/img
node browser/readme_images.mjs build/site build/demo --demo build/frames
python browser/readme_images.py gif build/frames docs/img/demo.gif   # precisa do Pillow
```

O site fica no GitHub Pages (fonte: GitHub Actions) e só é publicado com a variável do
repositório `PAGES_ENABLED=true`. Cada tag `v*` publica o
site; para publicar a `main` sem versão nova, use **Actions → Browser version → Run workflow**.

## Processo e verificações

O projeto segue *spec-driven development*: especificação, plano e tarefas ficam em
[`specs/`](../specs/) e os princípios do projeto em
[`.specify/memory/constitution.md`](../.specify/memory/constitution.md).

```bash
pytest
ruff check .
mypy
```

Veja [CONTRIBUTING.md](../CONTRIBUTING.md). **Nunca anexe notas de corretagem ou
dados pessoais em issues.**
