# Spec 011: investments abroad (Lei 14.754/2023)

**Branch**: `feat/foreign-investments` | **Created**: 2026-12-26 | **Status**: Implemented

## Why

Who buys shares and ETFs through a foreign broker owes 15% once a year, computed in reais with one
exchange rate for each date. Brokers report in dollars, so the conversion was done by hand.

## Sources, read on 2026-12-26

- [Lei 14.754/2023](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/L14754.htm)
- [IN RFB 2.180/2024](https://normasinternet2.receita.fazenda.gov.br/api/consulta-externa/ato/136603/visao/vigente)
- [Lei 7.713/1988](https://www.planalto.gov.br/ccivil_03/leis/l7713.htm), art. 16, § 2º
- [P&R IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf),
  questions 136, 140, 142, 469, 472, 474, 476, 601, 639 to 642, 645 and 653
- [Ministério da Fazenda, Q&A of the law](https://www.gov.br/fazenda/pt-br/acesso-a-informacao/perguntas-frequentes/tributacao-offshore/29-4-24-perguntas-e-respostas-offshores-lei-14-754-e-in-rfb-2-180.pdf),
  questions 16, 20, 21, 23 and 45
- [Manual do Meu Imposto de Renda, Eventos do Patrimônio](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/manual-mir/patrimonio/eventos-do-patrimonio)
  and [Resumo](https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/manual-mir/resumo)
- [Banco Central, open data of PTAX](https://dadosabertos.bcb.gov.br/dataset/taxas-de-cambio-todos-os-boletins-diarios)

The three norms are versioned in `legislacao/`.

## Requirements

- **FR-E01**: One tax a year, 15% of the net result, in the annual return; no DARF and no exemption
  (law art. 2º, § 1º; IN arts. 2º, § 2º, and 10; P&R 639 to 641).
- **FR-E02**: Purchases, sales, dividends and interest are converted at the closing **selling** rate
  of the date of the fact (law art. 15; IN art. 57). The exchange variation is part of the gain (law
  art. 3º, § 1º, II).
- **FR-E03**: Foreign tax is converted at the closing **buying** rate of the day it was paid (law
  art. 4º, § 2º; IN art. 12, § 3º).
- **FR-E04**: Income counts in the year it is received (IN art. 10, sole paragraph). A sale has an
  optional settlement date, which gives the rate and the year; without it, the date of the sale is
  used and the answer says so.
- **FR-E05**: Cost is the weighted average in reais (Lei 7.713/1988, art. 16, § 2º; P&R 601).
  Purchases of a day enter the average before its sales.
- **FR-E06**: Losses offset the income of the year, then of the next years, at face value (law art.
  9º; IN art. 11). A balance can be typed (`prejuizo_anterior`), from 31/12/2024 on.
- **FR-E07**: Foreign tax is deducted up to the tax here on the same income, never from another asset
  and never in another year (law art. 4º; IN art. 12, §§ 1º, 2º and 5º).
- **FR-E08**: The deduction is automatic only for Germany, the United Kingdom and the United States,
  for which P&R 136 waives the proof of reciprocity. For another country the investor writes `sim`
  in `abater`; `nao` leaves out tax that can be refunded there (law art. 4º, § 3º).
- **FR-E09**: Rows before 2024 are refused. What was held before enters as `saldo_inicial` at
  31/12/2023, with the cost in reais of the return, Abex included (law art. 14, § 4º, II).
- **FR-E10**: A date without a rate is refused, naming every one of them, the column to fill and the
  last rate before it. A typed rate comes before the table, and the answer says so.
- **FR-E11**: The output shows the fields of the return, how each line became reais, and what was
  left out.

## Decisions

| Decision | Why | Rejected |
|---|---|---|
| Table with USD, EUR and GBP since 2024 (65 KB) plus rate columns | Small; offline; any other currency still works | Only typed rates: hundreds of lookups by hand |
| Refuse a day without PTAX | Neither law nor IN names a substitute. Happens on Brazilian holidays, when New York is open | Previous business day: a guess |
| Selling rate for the cost | Law art. 15, IN art. 57 and P&R 474 agree | Buying rate, as in question 21 of the Fazenda Q&A: a leaflet does not change the law |
| Separate CSV and command | Other columns, and a yearly tax that never mixes with the monthly one | Extra columns in the B3 CSV |
| No list of tax treaties | Whether each one covers each income needs its text; `abater` leaves it to the investor | Deducting for every country with a treaty |
| Result of each asset rounded to cents, then added | It is what is typed in the return | Rounding only the total |

The table is a derived database under the ODbL (attribution and same license), stated in
`THIRD_PARTY_NOTICES.md`. `scripts/atualizar_ptax.py` rebuilds it and refuses conflicting bulletins
or a gap longer than 6 days.

## UNVERIFIED

| Point | What b3-ir does | Why it is open |
|---|---|---|
| `foreign_operation_costs` | Costs are neither added to the cost nor deducted: the higher tax | "No deduction from the base" (IN art. 10) may or may not reach brokerage; no answer names it |
| `foreign_credit_limit` | Limit on the income that was taxed abroad, within the result of the asset; the answer shows the wider amount | The texts have no example with losses or with a gain in the same asset |
| `foreign_opening_cost` | Uses the cost in reais of the return of 31/12/2023 | Only the Abex part is written; nothing is said about earlier exempt exchange variation |
| Type of the asset for ETFs and REITs | Not named | The manual lists the types and does not say which one to use |

## Not computed

- Cash in an account without interest: its exchange variation is not taxed (law art. 2º, § 3º; IN
  art. 3º), except when brought back to Brazil according to P&R 645, item 3. The balance still goes
  in the return at the selling rate of 31/12 (P&R 469). The output says that it is left out.
- An account that pays interest is a financial investment (P&R 645, item 2): interest goes in
  `juros`, and deposits and withdrawals as `compra` and `venda` of dollars at price 1.
- Cash in hand (IN arts. 4º to 7º), crypto assets, controlled companies, trusts, short sales, return
  of capital, spin-offs and mergers.
- Offsetting losses with profits of controlled companies (law art. 9º, § 1º).

## Contract

`b3-ir exterior ARQUIVO... --ano AAAA [--formato texto|json]`. Exit code 3 when a warning starts
with `UNVERIFIED`.

Columns: `data`, `tipo`, `ativo`, `moeda` (required); `quantidade`, `preco` (one unit), `valor` (whole
line), `custos`, `imposto`, `pais`, `abater`, `liquidacao`, `cotacao_venda`, `cotacao_compra`.

| `tipo` | Uses |
|---|---|
| `compra` | `quantidade`, `preco`, `custos`, `cotacao_venda` |
| `venda` | the same, plus `liquidacao`, `imposto`, `pais`, `abater`, `cotacao_compra` |
| `dividendo`, `juros` | `valor` before the foreign tax, `imposto`, `pais`, `abater`, both rates |
| `desdobramento`, `grupamento` | `quantidade` added or removed |
| `saldo_inicial` | `quantidade` and `valor`, the whole cost in reais, at 31/12 |
| `prejuizo_anterior` | `valor` in reais, at 31/12, without `ativo` |

A filled column that the type does not use is refused. Example: `examples/exterior.csv`.
