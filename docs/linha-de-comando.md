# Linha de comando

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

Os exemplos usam o arquivo de [`examples/`](../examples/):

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
[`specs/001-ir-mvp/contracts/cli.md`](../specs/001-ir-mvp/contracts/cli.md) e
[`specs/004-declaration-guide/spec.md`](../specs/004-declaration-guide/spec.md).
