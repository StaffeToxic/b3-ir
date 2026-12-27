# b3-ir

[![CI](https://github.com/StaffeToxic/b3-ir/actions/workflows/ci.yml/badge.svg)](https://github.com/StaffeToxic/b3-ir/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/StaffeToxic/b3-ir)](https://github.com/StaffeToxic/b3-ir/releases/latest)
[![CodeQL](https://github.com/StaffeToxic/b3-ir/actions/workflows/codeql.yml/badge.svg)](https://github.com/StaffeToxic/b3-ir/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/StaffeToxic/b3-ir/badge)](https://scorecard.dev/viewer/?uri=github.com/StaffeToxic/b3-ir)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

**Do extrato da B3 à declaração: o Imposto de Renda de ações, FIIs, ETFs, BDRs, Fiagros, opções,
mini-índice, mini-dólar, criptoativos e investimentos no exterior, calculado no seu computador.** Você abre os arquivos e vê o DARF de cada mês, o que
falta resolver e cada valor da declaração com o campo onde informar. Cada regra está ligada
ao texto da lei.

![Demonstração: aceite do termo, resumo do ano, DARFs, conferência, declaração, criptoativos, exterior e simulação](docs/img/demo.gif)

<sub>Todas as imagens usam dados fictícios.</sub>

[Guias curtos](https://staffetoxic.github.io/b3-ir/#guias) · [Baixar](#baixar) · [O que ele faz](#o-que-ele-faz) · [Seus arquivos](#seus-arquivos) ·
[Linha de comando](#linha-de-comando) · [O que ele não calcula](#o-que-ele-não-calcula) ·
[English](#english)

> [!WARNING]
> O b3-ir **não é consultoria tributária**. Você é o único responsável por conferir os
> valores e pela sua declaração. Leia o
> [Termo de Isenção de Responsabilidade](DISCLAIMER.md) antes de usar.

## Baixar

| Para | Como |
|---|---|
| **Usar agora, no navegador** | Abra **[staffetoxic.github.io/b3-ir](https://staffetoxic.github.io/b3-ir/)**. O cálculo roda na própria página e os seus arquivos não são enviados. Na primeira visita, baixa cerca de 24 MB; depois funciona sem internet. |
| **Windows, sem instalar nada** | Baixe o `b3-ir-windows-x64.exe` na [última versão](https://github.com/StaffeToxic/b3-ir/releases/latest) e dê dois cliques: o navegador abre com a página. |
| **macOS (Apple Silicon) e Linux (x64)** | Baixe `b3-ir-macos-arm64` ou `b3-ir-linux-x64` na [última versão](https://github.com/StaffeToxic/b3-ir/releases/latest), dê permissão com `chmod +x` e execute no terminal. |
| **Quem tem Python 3.11+** | `pip install "b3-ir[pdf] @ git+https://github.com/StaffeToxic/b3-ir"` e depois `b3-ir web` |

<details>
<summary>O Windows mostrou "O Windows protegeu o computador"?</summary>

O executável não é assinado digitalmente. Clique em **Mais informações → Executar assim
mesmo**. Para conferir que o arquivo saiu deste repositório, use o atestado de origem
(`gh attestation verify b3-ir-windows-x64.exe --repo StaffeToxic/b3-ir`) ou compare o
SHA-256 publicado na página da versão. Veja [SECURITY.md](SECURITY.md).

</details>

## O que ele faz

### Mostra o ano inteiro

Resultado de cada mês, vendas de ações contra o limite de isenção de R$ 20 mil, prejuízo a
compensar e proventos. Cada gráfico também abre como tabela.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/resumo-escuro.png">
  <img src="docs/img/resumo-claro.png" alt="Resumo do ano com quatro cartões e quatro gráficos: resultado, limite de isenção, prejuízo e proventos">
</picture>

### Controla os DARFs

Cada DARF aparece como pago, a vencer ou vencido, com a multa e os juros para pagamento
hoje. Registre os que você já pagou e baixe o arquivo para usar na próxima vez. Você também pode
baixar lembretes para a agenda do celular; eles não levam valores.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/darfs-escuro.png">
  <img src="docs/img/darfs-claro.png" alt="Lista de DARFs com dois pagos, dois vencidos com multa e juros e um a vencer">
</picture>

### Aponta o que resolver antes de declarar

DARF sem pagamento, ativo sem custo conhecido, negócio sem taxas, regra sem confirmação
oficial: o que muda os valores vem primeiro.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/conferencia-escuro.png">
  <img src="docs/img/conferencia-claro.png" alt="Conferência com um item a resolver, quatro a conferir e os demais certos">
</picture>

### Diz onde informar cada valor

Cada bem, rendimento e mês de renda variável vem com o campo da declaração, a descrição
pronta e um botão de copiar. Marque "Já preenchi" para não se perder. Dali você também imprime
o relatório ou baixa um **pacote para o contador**, com planilhas e o cálculo de cada mês.

Quando o ano termina, baixe também o **saldo do ano**: um arquivo com a carteira e os prejuízos de
31/12. No ano seguinte, envie-o no lugar das notas antigas.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/declaracao-escuro.png">
  <img src="docs/img/declaracao-claro.png" alt="Guia da declaração com os bens, o campo de cada um e botões de copiar">
</picture>

### Calcula criptoativos

A isenção de R$ 35 mil por mês, a troca de uma moeda por outra e o DARF próprio, para o que está em
corretora brasileira ou na sua carteira. Entra por um [CSV separado](#seus-arquivos).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/criptoativos-escuro.png">
  <img src="docs/img/criptoativos-claro.png" alt="Criptoativos: dois meses isentos, um com DARF e o saldo de cada moeda">
</picture>

### Calcula investimentos no exterior

O imposto de 15% de uma vez por ano, com o câmbio oficial de cada data, os dividendos e o imposto
já pago lá fora. O que a lei não detalha aparece como aviso.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/exterior-escuro.png">
  <img src="docs/img/exterior-claro.png" alt="Investimentos no exterior: avisos, conta do ano e valores de cada bem para a declaração">
</picture>

### Simula uma venda antes de você vender

Compare dois cenários lado a lado. No exemplo, vender 100 ações a menos mantém o mês dentro
da isenção. É uma estimativa do imposto, não uma recomendação de investimento.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/simulacao-escuro.png">
  <img src="docs/img/simulacao-claro.png" alt="Dois cenários de venda lado a lado, com o imposto de cada um">
</picture>

### E explica a conta

A apuração mensal mostra o cálculo passo a passo, com a lei de cada etapa: preço médio com
custos e eventos da B3, day trade separado por corretora, compensação de prejuízos e IRRF.

## Privacidade

- Tudo roda no seu computador: nada é enviado para a internet e não há telemetria.
- No site, a página baixa só o próprio programa e bloqueia a própria conexão antes de ler os
  arquivos. O GitHub, que o hospeda, vê o endereço IP de quem abre, nunca os arquivos.
- No programa instalado, a página só responde neste computador (`127.0.0.1`) e exige uma chave
  de acesso.
- Os arquivos são apagados ao fim de cada análise. A página não guarda nada.

## Seus arquivos

| Arquivo | O que traz |
|---|---|
| **Notas de corretagem** (PDF) | Negócios com custos e IRRF. É a fonte mais completa. |
| **Negociação**, da Área do Investidor da B3 (XLSX) | Negócios, para quando faltam notas. Não traz custos; se a nota do mesmo negócio existir, ela prevalece. |
| **Movimentação**, da Área do Investidor da B3 (XLSX) | Desdobramentos, grupamentos, bonificações, subscrições, proventos e aluguel de ações (para quem empresta). Renda fixa fica fora, com aviso. As vendas não são calculadas a partir dele: envie também o de Negociação ou as notas. |
| **CSV manual** | O que não estiver nos outros, como opções, saldo inicial e DARFs pagos. |

Envie todos juntos: linhas repetidas contam uma vez só. **Use uma pasta por corretora**,
porque day trade só existe dentro da mesma corretora:

```text
notas/
├── xp/        nota-2026-03-02.pdf ...
└── clear/     nota-2026-03-05.pdf ...
```

<details>
<summary><strong>Como montar o CSV manual</strong></summary>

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
| `imposto_acumulado` | Imposto abaixo de R$ 10, que não chegou a virar DARF | valor em `preco`; `ticker` vazio; data no último dia do mês |
| `darf_pago` | DARF que você já pagou | `data` do pagamento; mês do DARF (`2026-05`) em `ticker`; imposto em `preco`; multa e juros em `custos` |
| `troca_ticker` | A empresa mudou de código | `quantidade` recebida e o código novo em `novo_ticker` |
| `subscricao` | Ações ou cotas compradas com direito de subscrição | `quantidade` recebida e preço pago por unidade em `preco`; no `ticker`, o ativo, não o direito |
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

**Mini-índice e mini-dólar** (e os contratos cheios, IND e DOL) entram pelos ajustes da nota, em
reais, com sinal negativo se foi débito. Deixe `quantidade` vazia. Se opera em mais de uma corretora,
use a coluna opcional `corretora`:

| `tipo` | Para quê | Como preencher |
|---|---|---|
| `futuro_day_trade` | Resultado do dia em day trade | contrato completo (`WINZ26`) em `ticker`; ajuste em `preco`; `custos` e `irrf` da nota |
| `futuro_ajuste` | Ajuste do dia de uma posição que continua aberta | igual, sem `irrf` |
| `futuro_encerramento` | Último ajuste, no dia em que a posição toda termina | igual, com o `irrf` da nota |
| `futuro_parcial` | Só parte dos contratos foi encerrada, e o resto fica para outro mês | soma dos ajustes dos contratos encerrados em `preco`; lance antes o ajuste do dia em `futuro_ajuste` |

```text
data;tipo;ticker;quantidade;preco;custos;irrf
2026-01-30;futuro_ajuste;WDOH26;;300,00;2,00;
2026-02-03;futuro_encerramento;WDOH26;;900,00;2,00;0,05
2026-02-05;futuro_day_trade;WING26;;500,00;5,00;4,95
```

O imposto conta todo no mês em que a posição termina, e não no mês de cada ajuste.

</details>

<details>
<summary><strong>Como lançar criptoativos</strong></summary>

Criptoativos usam um CSV separado, como o de [`examples/criptoativos.csv`](examples/criptoativos.csv).
Envie-o junto com os outros arquivos, e a página abre a aba **Criptoativos**.

```text
data;tipo;ativo;quantidade;valor;taxas;local;novo_ativo;nova_quantidade
2026-01-12;compra;BTC;0,5;100000,00;200,00;brasil;;
2026-08-20;troca;BTC;0,05;15000,00;0;brasil;ETH;1,5
```

- `tipo`: `compra`, `venda`, `troca` ou `saldo_inicial`.
- `valor`: o total em reais, sem as taxas. Na troca, o valor de mercado no dia.
- `local`: `brasil` (corretora brasileira), `propria` (carteira sua) ou `exterior`.
- Ponha as linhas da data mais antiga para a mais nova, em um arquivo só.

O b3-ir mostra o DARF de cada mês, a isenção de R$ 35 mil e o custo para a declaração. O que está em
corretora no exterior tem outra regra e não é calculado. Staking, mineração e airdrop também não.
A conta vai no pacote do contador, e os DARFs a vencer entram nos lembretes, mesmo os que você já pagou.
Esses valores não entram no imposto mínimo.

</details>

<details>
<summary><strong>Como lançar investimentos no exterior</strong></summary>

Ações, ETFs, dividendos e juros no exterior usam um CSV separado, como o de
[`examples/exterior.csv`](examples/exterior.csv). Envie-o junto com os outros arquivos, e a página abre
a aba **Exterior**.

```text
data;tipo;ativo;quantidade;preco;valor;moeda;imposto;pais;liquidacao
2025-02-10;compra;AAPL;10;230,00;;USD;;;
2025-05-15;dividendo;AAPL;;;2,60;USD;0,78;Estados Unidos;
2025-08-20;venda;AAPL;4;260,00;;USD;;;2025-08-21
```

- `tipo`: `compra`, `venda`, `dividendo`, `juros`, `desdobramento`, `grupamento`, `saldo_inicial` ou
  `prejuizo_anterior`.
- `preco`: de uma unidade, na moeda estrangeira. `valor`: o total do dividendo ou dos juros, antes do
  imposto de lá.
- `liquidacao`: o dia em que o dinheiro da venda entrou. É ele que define o câmbio e o ano.
- O que você já tinha antes de 2024 entra como `saldo_inicial` em `2023-12-31`, com o custo total em
  reais da declaração na coluna `valor`.
- Dólar, euro e libra são convertidos pela cotação do Banco Central, que vem no programa. Em outra
  moeda, ou em dia sem cotação, preencha `cotacao_venda` (e `cotacao_compra`, se houve imposto lá).

O imposto é de 15% uma vez por ano, na declaração, sem DARF mensal e sem isenção por valor de venda.
Dinheiro parado em conta sem rendimento fica fora desta conta, mas vai na declaração. A conta vai no
pacote do contador, mas esses valores não entram no imposto mínimo.

</details>

## Linha de comando

| Comando | Para quê |
|---|---|
| `b3-ir web` | Abrir a página no navegador |
| `b3-ir mensal` | Apuração e DARF de cada mês |
| `b3-ir explicar` | Passo a passo de um mês, com a lei de cada etapa |
| `b3-ir posicoes` | Carteira e preço médio |
| `b3-ir simular` | Imposto estimado de uma venda |
| `b3-ir imposto-minimo` | Estimativa do imposto mínimo de quem recebe mais de R$ 600 mil no ano (desde 2026) |
| `b3-ir darf` | Multa e juros de um DARF atrasado |
| `b3-ir conferir` | O que resolver antes de declarar |
| `b3-ir declaracao` | Cada valor da declaração e o campo onde informar |
| `b3-ir anual` | Dados da declaração em texto, JSON ou CSV |
| `b3-ir pacote` | ZIP com planilhas e relatório para o contador |
| `b3-ir cripto` | Imposto sobre criptoativos mantidos no Brasil |
| `b3-ir exterior` | Imposto anual sobre investimentos no exterior |
| `b3-ir fechar` | Saldo de 31/12 em CSV, para começar o ano seguinte |
| `b3-ir calendario` | Lembretes dos DARFs a vencer, para a agenda |

Os exemplos usam o arquivo de [`examples/`](examples/):

```bash
b3-ir mensal examples/operacoes.csv
b3-ir explicar 2026-05 examples/operacoes.csv
b3-ir posicoes examples/operacoes.csv --data 2026-04-30
b3-ir simular examples/operacoes.csv --vender ITSA4:60:13,50 --data 2026-06-10
b3-ir imposto-minimo examples/operacoes.csv --ano 2026 --outros-rendimentos 900000 --imposto-ajuste 20000
b3-ir darf --valor 91,81 --periodo 2026-05 --pagamento 2026-08-10
b3-ir conferir examples/operacoes.csv --ano 2026
b3-ir declaracao examples/operacoes.csv --ano 2026
b3-ir anual examples/operacoes.csv --ano 2026 --formato csv --saida declaracao/
b3-ir pacote examples/operacoes.csv --ano 2026 --saida contador-2026.zip
b3-ir calendario examples/operacoes.csv --saida darfs.ics
b3-ir cripto examples/criptoativos.csv --ano 2026
b3-ir exterior examples/exterior.csv --ano 2025
```

Trecho da saída de `mensal`:

```text
== 2026-05 ==
  Ações (day trade)           R$ 490,00
  Prejuízo a compensar: comum: R$ 4.020,00
  IRRF deduzido                 R$ 6,19
  DARF 6015: R$ 91,81 (período 2026-05, vence 30/06/2026)
```

O código de saída `3` indica que há algo a resolver: arquivo não suportado, regra sem
confirmação ou item bloqueante na conferência. Os contratos estão em
[`specs/001-ir-mvp/contracts/cli.md`](specs/001-ir-mvp/contracts/cli.md) e
[`specs/004-declaration-guide/spec.md`](specs/004-declaration-guide/spec.md).

## O que ele não calcula

Ficam de fora termo, outros futuros além de WIN, IND, WDO e DOL, venda a descoberto, FI-Infra, FIP,
FIDC, renda fixa e ETFs de renda fixa. No exterior, ficam de fora criptoativos, empresas que você
controla e trusts. Quando um deles aparece nos seus arquivos, o b3-ir **recusa e avisa**, em vez de
calcular errado em silêncio.

Também há limites que você precisa conhecer:

- **Venda sem a compra:** se faltar a compra de um ativo vendido, esse ativo fica fora do
  cálculo e o b3-ir diz qual é. A venda ainda conta no limite de R$ 20 mil, mas o lucro dela
  não entra no imposto: informe a compra ou o `saldo_inicial` pelo CSV.
- **Notas em PDF:** cada nota é conferida com os totais impressos nela. Se a soma não bater, a
  nota inteira é recusada, com os dois valores; lance esses negócios pelo CSV.
- **Nomes dos campos da declaração:** são os de 2026. Para os anos seguintes, a página avisa
  que eles podem mudar.
- **Arquivo da declaração (.DEC):** o b3-ir não lê nem compara. A Receita publicou a descrição
  desse arquivo só até a declaração de 2023, e ler os mais novos por aproximação poderia apontar
  diferenças que não existem. Use `b3-ir declaracao` para conferir cada valor e o campo dele.
- **Opções:** entram pelo CSV ou pelo extrato de Negociação. Nota de corretagem com opções é
  recusada, porque ainda não houve uma nota real para conferir a leitura.
- **Pontos em que a lei não é clara:** aparecem como `UNVERIFIED` ou como aviso, para você
  conferir. As dúvidas estão reunidas em [perguntas para um contador](docs/perguntas-para-contador.md).

## Por que confiar na conta

- **Toda regra fiscal tem fonte legal citada** em [`docs/regras-fiscais.md`](docs/regras-fiscais.md),
  e o texto da lei está em [`legislacao/`](legislacao/), com o SHA-256 da fonte oficial. Um
  teste falha se uma lei citada não estiver lá.
- **Valores exatos:** dinheiro em `Decimal`, nunca ponto flutuante.
- **Testes** no Windows, macOS e Linux, incluindo carteiras geradas ao acaso para conferir se
  as contas fecham.

## Ajude a validar

O b3-ir precisa de testes com arquivos reais. Não é preciso programar:

- **Extrato de Negociação da B3:** o leitor foi escrito sem um arquivo real em mãos.
  Confirme os títulos das colunas na [issue 5](https://github.com/StaffeToxic/b3-ir/issues/5).
- **Notas de corretagem:** só foram testadas com uma nota de exemplo. Conte se a da sua
  corretora foi lida na [issue 6](https://github.com/StaffeToxic/b3-ir/issues/6).

**Nunca anexe notas, extratos ou dados pessoais.** Para programar, veja o
[guia de desenvolvimento](docs/desenvolvimento.md) e o [CONTRIBUTING.md](CONTRIBUTING.md).

## Projetos parecidos

- [COIR](https://github.com/MarceloPCF/COIR): aplicativo para Windows, que também calcula
  futuros. Licença AGPL-3.0.
- [correpy](https://github.com/thiagosalvatore/correpy): biblioteca Python que lê notas
  SINACOR, sem cálculo de imposto. Licença Apache-2.0.

## English

**b3-ir computes Brazilian income tax on B3 stock, REIT (FII), ETF, BDR, Fiagro, option and mini-futures trades, on
your own computer.** It reads SINACOR brokerage notes (PDF) and B3 investor-area
statements (XLSX), takes crypto assets held in Brazil from a CSV, keeps the weighted average cost through splits and bonus
shares, pairs day trades per broker, and produces the monthly tax slips (DARF) and
the annual return (DIRPF) data. The local web page shows charts of the year, tracks paid
and overdue DARFs with fine and interest, lists what to fix before filing, gives each value
with the form field it goes in, compares two sales before you make them, and exports a
package for your accountant.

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

A leitura de notas em PDF (extra `pdf`) usa o correpy, que depende do PyMuPDF, licenciado
como **AGPL-3.0**. Por isso ela é opcional: o b3-ir em si continua MIT, e só quem instala
`b3-ir[pdf]` passa a usar código AGPL.
