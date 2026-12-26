# Spec 013: futures at B3 (WIN, WDO, IND and DOL)

**Branch**: `feat/futures` | **Created**: 2026-12-26 | **Status**: Implemented, manual CSV only

## Why

Mini index and mini dollar are the usual contracts of people who day trade. b3-ir refused them, so
the month of whoever trades both shares and futures was wrong: they share the loss balances, the
withheld tax and the DARF.

## Rules

| Rule | Source | Status |
|---|---|---|
| The result of a contract is the sum of its daily adjustments, from opening to closing or settlement | Lei 11.051/2004, art. 32, § 1º; IN RFB 1.585/2015, art. 61 and sole paragraph | VERIFIED |
| It counts in the month the contract is settled, transferred or closed, not when each adjustment is received. This holds for individuals | Lei 11.051/2004, art. 32, caput and § 2º, II; IN 1.585, art. 61; Receita Federal, Perguntas e Respostas IRPF 2026, question 728 | VERIFIED |
| A partial closing has a result of its own | Perguntas e Respostas IRPF 2026, question 728 ("total ou parcial") | VERIFIED |
| 15% on common operations | Lei 11.033/2004, art. 2º, II; IN 1.585, art. 57 | VERIFIED |
| 20% on day trade, defined by the same day, asset and broker | Lei 11.033/2004, art. 2º, I; IN 1.585, art. 65, §§ 1º and 11, I | VERIFIED |
| No R$ 20 mil exemption: it covers shares in the spot market (and gold), and never day trade | IN 1.585, arts. 59, I and II, and 65, § 15 | VERIFIED |
| Withholding of 0.005% on the positive sum of the adjustments, at closing, per contract and maturity. Up to R$ 1.00 in the month it is waived | Lei 11.033/2004, art. 2º, § 1º; IN 1.585, art. 63, I, § 1º, I, §§ 4º and 5º | VERIFIED |
| Withholding of 1% on the positive result of day trades, after the losses of the same day | IN 1.585, art. 65, caput, § 1º, II and § 4º | VERIFIED |
| Common losses offset common gains of shares, options and futures alike; day-trade losses offset only day trade | IN 1.585, arts. 64 (it names arts. 58 and 60 to 62) and 65, §§ 10 and 11 | VERIFIED |
| Costs needed for the trades are deducted | IN 1.585, art. 56, §§ 3º and 4º | VERIFIED |
| Futures go in "Renda Variável" of the annual return, in Operações Comuns or Day-Trade | Receita Federal, manual do Meu Imposto de Renda, Rendimentos do Capital | VERIFIED |

Sources outside `legislacao/`:

- Perguntas e Respostas IRPF 2026, v1.00 of 2026-04-23:
  https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf
- Manual of the return:
  https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/manual-mir/rendimentos/rendimentos-do-capital
- Receita Federal's own calculator, ReVar, does not cover futures yet, so there is nothing to compare
  with: https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/pagamento/renda-variavel/manual/manual-de-utilizacao-do-revar-renda-variavel

## Contracts

From the product pages of b3.com.br and, for the minis, their contract specifications, read on
2026-12-26. The program does not use the multipliers: they are here for a later version and for
checking by hand.

| Code | Size | Minimum change | Adjustment in reais | Expiry |
|---|---|---|---|---|
| WIN | R$ 0.20 per point | 5 points (R$ 1.00) | points x 0.20 x contracts | Wednesday closest to the 15th, even months |
| IND | R$ 1.00 per point | 5 points (R$ 5.00) | points x 1 x contracts | same as WIN |
| WDO | US$ 10,000, quoted in R$ per US$ 1,000 | R$ 0.50 (R$ 5.00) | difference x 10 x contracts | first session of the month |
| DOL | US$ 50,000, quoted in R$ per US$ 1,000 | R$ 0.50 (R$ 25.00) | difference x 50 x contracts | first session of the month |

- WIN: https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/futuro-mini-de-ibovespa.htm
  and https://www.b3.com.br/lumis/portal/file/fileDownload.jsp?fileId=8A828D2951C9C377015221CF257F5253
- IND: https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/futuro-de-ibovespa.htm
- WDO: https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/moedas/futuro-mini-de-taxa-de-cambio-de-reais-por-dolar-comercial.htm
  and https://www.b3.com.br/lumis/portal/file/fileDownload.jsp?fileId=8A828D2951C9C3770152217147854FA8
- DOL: https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/moedas/futuro-de-taxa-de-cambio-de-reais-por-dolar-comercial.htm
- Code (contract, month letter, two digits of the year): Manual de Procedimentos Operacionais de
  Negociação, https://sistemasweb.b3.com.br/normativos/ARS.0184.PDF

The amounts per tick are the size times the minimum change, not a figure quoted by B3.

## Requirements

- **FR-F01**: The manual CSV accepts four row types. `ticker` is the full code (WINZ26), `preco` the
  amount in reais, negative when debited, and `quantidade` stays empty.

  | Type | Meaning |
  |---|---|
  | `futuro_day_trade` | Result of the day trades of the day |
  | `futuro_ajuste` | Adjustment of the day of a position that stays open |
  | `futuro_encerramento` | Last adjustment, on the day the whole position ends |
  | `futuro_parcial` | Part of the adjustments and costs already entered that belongs to contracts closed that day |

- **FR-F02**: `futuro_encerramento` realizes the sum of the adjustments of that contract and broker,
  less the costs, on its date. When the sum started in an earlier month, a warning says so.
- **FR-F03**: `futuro_parcial` moves money out of the open position and adds none, so the sum of the
  rows is always the sum of the notes. It is needed only when the rest is closed in a later month.
- **FR-F04**: An open position has no tax. Its adjustments and expiry month are shown in a warning.
- **FR-F05**: `futuro_encerramento` without earlier rows is taken as the whole sum, with a warning.
- **FR-F06**: Refused: another contract, an incomplete code, a date after the month of expiry, a
  missing amount, a filled `quantidade`, IRRF in `futuro_ajuste`, and a `futuro_parcial` without
  earlier adjustments or with more costs than entered. The last two leave out only that position.
- **FR-F07**: A futures contract typed as `compra` or `venda` is refused with the way to enter it.
  The adjustments typed for the same contract still count.
- **FR-F08**: A futures trade in the Negociação statement has no adjustment. Each day without a row
  of that contract in the CSV makes the result incomplete.
- **FR-F09**: The results join the common and day-trade groups. The monthly report, the CSV files and
  `explicar` show futures apart. Files without futures give the same output as before, byte by byte.
- **FR-F10**: `fechar` writes one `futuro_ajuste` for each open position, with the adjustments less
  the costs, and a `corretora` column when a position has one. The next year then gets the same result.
- **FR-F11**: The package has `futuros.csv` with the rows typed, when there are any.

## Decisions

- **Rows with the daily result, not trades and prices.** The note already has the adjustments in
  reais. Computing them needs the settlement price of every day, which b3-ir does not have and may not
  fetch at runtime. Rejected for now.
- **Counting each adjustment in the month it is received** is simpler and common in spreadsheets, but
  it contradicts art. 61 and art. 32 of Lei 11.051. Rejected.
- **Quantities to split a partial closing by proportion.** Art. 61 asks for the adjustments of each
  contract, and contracts opened on different days have different ones. A proportion would be a guess.
  The investor states the amount.
- **Rows as events of the ledger.** Every command already receives them, so no signature changed.
- **Withheld tax is typed, not computed**, as for shares.

## Open points (UNVERIFIED)

- **BM&F note (PDF)**: no public official sample was found, so no layout is claimed. correpy 0.6 has
  parsers for the spot-market layout only: it looks for the title "Negócios realizados" and has no
  field for adjustments. A synthetic page with the headings of a BM&F note came back as a note without
  trades. b3-ir refuses it and points to the CSV.
- **Statement**: the name of the futures market in Negociação was not seen in a real file. The program
  goes by the contract code, not by that name.
- **Month of the costs**: no text says when to deduct the costs of the days before the closing. b3-ir
  deducts them with the result of the position, which never brings a deduction forward.
- **Expiry of WDO and DOL**: the last trading session is in the month before the maturity date. The
  contract is settled on the maturity date, so a position held to the end is closed on that date (B3
  specification, clause 3; IN 1.585, art. 61, "liquidação dos contratos"). No text of Receita Federal
  about this case was found. The program uses the date the investor types.
- **Open contracts on 31/12**: the manual does not say whether they go in "Bens e Direitos". The
  program says so and does not list them. Margin deposits are not covered.
- **Lei 11.051 from 2027**: Planalto notes that Lei Complementar 214/2025 affects the law. A secondary
  site shows a new caput for art. 32 from 2027-01-01, still with recognition at closing. Check again
  when Planalto publishes the compiled text.
- **Not covered**: other futures (DI1, commodities, bitcoin, shares), options on futures, exercise of
  options into futures, structured rollovers as one row, and hedge rules for companies.
