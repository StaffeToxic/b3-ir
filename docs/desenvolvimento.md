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
├── web/         interface local: servidor só em 127.0.0.1 e página única
├── rules.py     registro único de regras fiscais com fonte legal
└── cli.py       comando b3-ir
```

Testes de arquitetura garantem que o domínio não faz I/O, não acessa a rede e não
usa `float`.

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
