# b3-ir

[![CI](https://github.com/StaffeToxic/b3-ir/actions/workflows/ci.yml/badge.svg)](https://github.com/StaffeToxic/b3-ir/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/StaffeToxic/b3-ir)](https://github.com/StaffeToxic/b3-ir/releases/latest)
[![CodeQL](https://github.com/StaffeToxic/b3-ir/actions/workflows/codeql.yml/badge.svg)](https://github.com/StaffeToxic/b3-ir/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/StaffeToxic/b3-ir/badge)](https://scorecard.dev/viewer/?uri=github.com/StaffeToxic/b3-ir)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

**Calcule o Imposto de Renda de ações, FIIs e ETFs da B3 no seu computador**:
preço médio, apuração mensal, DARF, day trade, isenção de vendas de ações e os
dados da declaração anual (DIRPF). Interface no navegador, linha de comando e
biblioteca Python — com cada regra ligada ao texto da lei.

![b3-ir em uso: aceite do termo, dados de exemplo, resumo, apuração mensal e declaração anual](docs/img/demo.gif)

> 🇺🇸 **English summary below** — [jump to it](#english).

## Baixar

| Para | Como |
|---|---|
| **Windows, sem instalar nada** | Baixe o `b3-ir-windows-x64.exe` na [última versão](https://github.com/StaffeToxic/b3-ir/releases/latest) e dê dois cliques: o navegador abre com a interface. |
| **macOS (Apple Silicon) e Linux (x64)** | Baixe `b3-ir-macos-arm64` ou `b3-ir-linux-x64` na [última versão](https://github.com/StaffeToxic/b3-ir/releases/latest), dê permissão com `chmod +x` e execute no terminal. |
| **Quem tem Python 3.11+** | `pip install "b3-ir[pdf] @ https://github.com/StaffeToxic/b3-ir/releases/download/v0.2.0/b3_ir-0.2.0-py3-none-any.whl"` e depois `b3-ir web` |

O executável não é assinado digitalmente, então o Windows pode mostrar "O Windows
protegeu o computador": clique em **Mais informações → Executar assim mesmo**.
Para conferir que o arquivo saiu deste repositório, use o atestado de origem
(`gh attestation verify b3-ir-windows-x64.exe --repo StaffeToxic/b3-ir`) ou compare o
SHA-256 publicado na página da versão. Veja [SECURITY.md](SECURITY.md).

> [!WARNING]
> **Versão 0.2.** O b3-ir **não é consultoria tributária**. Você é o único responsável por
> conferir os valores e pela sua declaração. Leia o
> [Termo de Isenção de Responsabilidade](DISCLAIMER.md) antes de usar.

## Princípios

- **Toda regra fiscal tem fonte legal citada** em [`docs/regras-fiscais.md`](docs/regras-fiscais.md),
  e o texto da lei está versionado em [`legislacao/`](legislacao/) (Planalto e Receita
  Federal, com SHA-256 da fonte). Um teste falha se uma lei citada não estiver lá.
  Regra não confirmada aparece como `UNVERIFIED` no relatório.
- **Valores exatos**: dinheiro em `Decimal`, nunca ponto flutuante.
- **Privacidade**: tudo roda localmente, sem acesso à internet e sem telemetria.
- **Escopo honesto**: futuros, termo, FI-Infra, FIP, FIDC, ETFs de renda fixa, renda fixa, criptoativos, ativos no
  exterior, aluguel de ações e venda a descoberto ficam de fora e são **recusados
  explicitamente**, nunca calculados em silêncio.

> **Sobre o extra `pdf`:** a leitura de notas usa o correpy, que depende do
> PyMuPDF, licenciado como **AGPL-3.0**. Por isso ele é opcional: o b3-ir em si
> continua MIT, e só quem instala `b3-ir[pdf]` passa a usar código AGPL.

## Uso

### Interface no navegador

```bash
b3-ir web
```

Abre uma página no seu navegador. Marque o aceite do termo de isenção de
responsabilidade (pedido a cada uso), arraste as notas, os extratos ou uma pasta
inteira. Há um botão para testar com dados de exemplo. A página mostra:

- **Resumo**: resultado por mês, vendas de ações e o limite de R$ 20 mil, prejuízo a
  compensar e proventos, em gráficos que também abrem como tabela.
- **DARFs**: pagos, a vencer e vencidos, com multa e juros para pagamento hoje.
- **Apuração mensal** e **carteira**, com o cálculo de cada mês passo a passo.
- **Conferência**: o que resolver antes de declarar.
- **Declaração**: cada valor com o campo onde informar, um botão de copiar e a marca
  "Já preenchi". Dali sai também o pacote para o contador (planilhas e relatório) e a
  versão para imprimir ou salvar em PDF.
- **Simulação**: o imposto de uma venda antes de fazê-la, com dois cenários lado a lado.

A página não guarda nada: baixe o arquivo de pagamentos de DARF e envie-o junto com os
outros na próxima vez.

O servidor escuta só em `127.0.0.1`, exige um token (guardado na sua pasta de
configuração, para que uma aba aberta continue valendo depois de reiniciar), não
carrega nada da internet e apaga os arquivos ao fim de cada análise.

![Tela inicial com o aceite do termo](docs/img/interface-inicio.png)

![Resumo do ano: DARF, isentos, prejuízo a compensar e pendências](docs/img/interface-resultado.png)

![Apuração mensal com a guia de DARF](docs/img/interface-mensal.png)

### Linha de comando

As entradas podem ser notas de corretagem em PDF (com o extra `pdf`), os extratos
da Área do Investidor da B3 em XLSX ou um CSV simples, todos juntos:

- **Negociação** (XLSX): operações, quando você não tem todas as notas. Não traz
  custos; se a nota da mesma operação existir, a nota prevalece.
- **Movimentação** (XLSX): desdobramentos, grupamentos, bonificações e proventos.

Para as notas, **use uma pasta por corretora**: o nome da pasta identifica a
corretora, e day trade só existe dentro da mesma corretora.

```text
notas/
├── xp/        nota-2026-03-02.pdf ...
└── clear/     nota-2026-03-05.pdf ...
```

O CSV manual está em [`examples/operacoes.csv`](examples/operacoes.csv):

```text
data;tipo;ticker;quantidade;preco;custos;irrf
2026-01-05;compra;ITSA4;1000;10,00;5,00;0
2026-02-10;venda;ITSA4;400;12,00;2,00;0,24
2026-04-01;bonificacao;ITSA4;60;5,00;;
```

O CSV também aceita, com a coluna opcional `novo_ticker`:

| `tipo` | Para quê | Como preencher |
|---|---|---|
| `saldo_inicial` | Começar sem todas as notas antigas | `quantidade` e preço médio no fim do dia |
| `prejuizo_anterior` | Prejuízo de meses ou anos anteriores | `ticker` = `COMUM`, `DAY_TRADE` ou `FII` (inclui Fiagro); valor em `preco`; data no último dia do mês |
| `darf_pago` | DARF que você já pagou | `data` do pagamento; mês do DARF (`2026-05`) em `ticker`; imposto em `preco`; multa e juros em `custos` |
| `troca_ticker` | A empresa mudou de código | `quantidade` recebida e o código novo em `novo_ticker` |
| `restituicao_capital` | Redução de capital de ações | valor total recebido em `preco` |
| `vencimento` | Opção que venceu sem exercício | `quantidade` |
| `exercicio` | Opção exercida | `quantidade` de ações, preço de exercício em `preco` e a ação em `novo_ticker` |

```text
data;tipo;ticker;quantidade;preco;custos;irrf;novo_ticker
2025-12-31;saldo_inicial;PETR4;100;25,00;;;
2025-12-31;prejuizo_anterior;COMUM;;800,00;;;
2026-01-06;venda;PETRA30;100;2,00;5,00;0,01;
2026-01-16;exercicio;PETRA30;100;30,00;3,00;;PETR4
```

Opções entram pelo CSV ou pelo extrato de Negociação. Nota de corretagem com opções é
recusada: ainda não houve uma nota real para conferir a leitura.

```bash
b3-ir mensal examples/operacoes.csv
b3-ir posicoes examples/operacoes.csv --data 2026-04-30
b3-ir mensal examples/operacoes.csv --formato json
b3-ir anual examples/operacoes.csv --ano 2026
b3-ir anual examples/operacoes.csv --ano 2026 --formato csv --saida declaracao/

# cada valor da declaração e o campo onde informar
b3-ir declaracao examples/operacoes.csv --ano 2026
# o que resolver antes de declarar
b3-ir conferir examples/operacoes.csv --ano 2026
# planilhas e relatório para o contador
b3-ir pacote examples/operacoes.csv --ano 2026 --saida contador-2026.zip
# passo a passo de um mês, com a lei de cada etapa
b3-ir explicar 2026-05 examples/operacoes.csv
# quanto de imposto uma venda geraria (estimativa, não é recomendação)
b3-ir simular examples/operacoes.csv --vender ITSA4:60:13,50 --data 2026-06-10
# multa e juros de um DARF atrasado
b3-ir darf --valor 91,81 --periodo 2026-05 --pagamento 2026-08-10
```

Saída (trecho):

```text
== 2026-05 ==
  Ações (day trade)           R$ 490,00
  Prejuízo a compensar: comum: R$ 4.020,00
  IRRF deduzido                 R$ 6,19
  DARF 6015: R$ 91,81 (período 2026-05, vence 30/06/2026)
```

Código de saída `3` indica resultado incompleto: arquivo não suportado ou regra
ainda `UNVERIFIED`. O contrato completo está em
[`specs/001-ir-mvp/contracts/cli.md`](specs/001-ir-mvp/contracts/cli.md).

## Ajude a validar

O b3-ir está na versão 0.2 e precisa de testes com arquivos reais. Não é preciso programar:

- **Extrato de Negociação da B3:** o leitor foi escrito sem um arquivo real em mãos.
  Confirme os títulos das colunas na [issue 5](https://github.com/StaffeToxic/b3-ir/issues/5).
- **Notas de corretagem:** só foram testadas com uma nota de exemplo. Conte se a da sua
  corretora foi lida na [issue 6](https://github.com/StaffeToxic/b3-ir/issues/6).

**Nunca anexe notas, extratos ou dados pessoais.** Para programar, veja o
[guia de desenvolvimento](docs/desenvolvimento.md) e o [CONTRIBUTING.md](CONTRIBUTING.md).

## Projetos parecidos

- [COIR](https://github.com/MarceloPCF/COIR): aplicativo para Windows, mais completo
  (opções, futuros, multa e juros do DARF). Licença AGPL-3.0.
- [correpy](https://github.com/thiagosalvatore/correpy): biblioteca Python que lê
  notas SINACOR, sem cálculo de imposto. Licença Apache-2.0.

O b3-ir é uma **biblioteca + CLI multiplataforma** com licença MIT, para quem quer
integrar o cálculo em scripts, planilhas ou outros sistemas, com cada regra
rastreável até o texto da lei.

## English

**b3-ir computes Brazilian income tax on B3 stock, REIT (FII), ETF, BDR, Fiagro and option trades, on
your own computer.** It reads SINACOR brokerage notes (PDF) and B3 investor-area
statements (XLSX), keeps the weighted average cost through splits and bonus
shares, pairs day trades per broker, and produces the monthly tax slips (DARF) and
the annual return (DIRPF) data.

What makes it different:

- **Every tax rule is traced to the law.** Rates, limits and deadlines live in one
  registry (`src/b3_ir/rules.py`), each with its legal citation and validity dates;
  the official texts are versioned as Markdown in [`legislacao/`](legislacao/), with
  the SHA-256 of the downloaded source. A test fails if a cited law is missing.
- **Exact money.** `Decimal` everywhere; architecture tests forbid `float`, I/O and
  network access in the domain core.
- **Refuses instead of guessing.** Unknown tickers, short sales and out-of-scope
  instruments are reported, never silently computed.
- **Local-first and private.** The optional web UI binds to `127.0.0.1` only, uses a
  per-user token, loads nothing from the internet and deletes uploads after each run.
- **Supply-chain hygiene.** CI on Linux, Windows and macOS (Python 3.11–3.13),
  CodeQL, OpenSSF Scorecard, Dependabot, SHA-pinned actions and build-provenance
  attestations for release binaries.
- **Spec-driven.** Specs, plans, contracts and research decisions are in
  [`specs/`](specs/).

Quick start: download `b3-ir-windows-x64.exe` from the
[latest release](https://github.com/StaffeToxic/b3-ir/releases/latest), or
`pip install` the wheel and run `b3-ir web`. The UI and docs are in Portuguese,
since the tax rules are Brazilian.

**Not tax advice** — see the [disclaimer](DISCLAIMER.md) (Portuguese).

## Licença

[MIT](LICENSE) © 2026 Anthony Oliveira. Uso sujeito ao
[Termo de Isenção de Responsabilidade](DISCLAIMER.md).
