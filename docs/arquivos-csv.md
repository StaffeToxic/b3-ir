# Arquivos CSV do b3-ir

O que não está nas notas nem nos extratos da B3 entra por CSV, separado por ponto e vírgula. Há três
tipos de arquivo, e você pode enviar todos juntos:

- [CSV manual](#csv-manual): opções, mini-índice, mini-dólar, saldo inicial, prejuízos e DARFs pagos.
- [Criptoativos](#criptoativos)
- [Investimentos no exterior](#investimentos-no-exterior)

## CSV manual

O CSV manual está em [`examples/operacoes.csv`](../examples/operacoes.csv):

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

## Criptoativos

Criptoativos usam um CSV separado, como o de [`examples/criptoativos.csv`](../examples/criptoativos.csv).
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

## Investimentos no exterior

Ações, ETFs, dividendos e juros no exterior usam um CSV separado, como o de
[`examples/exterior.csv`](../examples/exterior.csv). Envie-o junto com os outros arquivos, e a página abre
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
