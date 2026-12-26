# Spec 012: crypto assets of individuals

Texts read on 2026-12-26. Every rule below was read in the official text at the URL given, with
the exceptions listed under UNVERIFIED.

## Rules

| # | Rule | Source | Status |
|---|---|---|---|
| R1 | The gain on each sale is capital gain, taxed at 15% up to R$ 5 million, then 17.5%, 20% and 22.5% | Lei 8.981/1995, art. 21 (Lei 13.259/2016); P&R IRPF 2026, question 653, item 2 | VERIFIED |
| R2 | Exempt when the sales of the month, of all kinds of crypto together, are R$ 35,000 or less. Above it, every gain of the month is taxed | Lei 9.250/1995, art. 22; IN SRF 599/2005, art. 1º, II and § 1º, I; SC Cosit 214/2021 | VERIFIED |
| R3 | A swap of one crypto for another is a sale, at the market value in reais | SC Cosit 214/2021; P&R 653; IN SRF 84/2001, art. 19, II | VERIFIED |
| R4 | **A loss is never offset, not even in the same month** | IN SRF 84/2001, art. 2º, sole paragraph | VERIFIED |
| R5 | Brokerage paid by the seller is deducted from the sale; brokerage paid by the buyer is part of the cost | IN SRF 84/2001, art. 19, § 4º, and art. 17, II | VERIFIED |
| R6 | Due on the last business day of the following month | Lei 8.981/1995, art. 21, § 1º; IN SRF 84/2001, art. 30, § 3º, I | VERIFIED |
| R7 | DARF code 4600 for sales until March 2026 | P&R 653 | VERIFIED |
| R8 | **DARF code 1897 for sales from May 2026** | ADE Codar 16/2026; Agenda Tributária of 30/06/2026 (period 31/05/2026) | VERIFIED |
| R9 | A DARF under R$ 10 is not paid; it joins later tax **of the same code** | Lei 9.430/1996, art. 68, § 1º | VERIFIED |
| R10 | Crypto kept at or traded through an institution abroad is a financial investment abroad: 15% in the yearly return, no exemption | Lei 14.754/2023, arts. 2º and 3º; IN RFB 2.180/2024, art. 9º, §§ 1º and 2º | VERIFIED, not computed here |
| R11 | Crypto kept by an investor who lives in Brazil, without an intermediary, is not abroad | P&R 473; P&R on Lei 14.754, question 19 | VERIFIED |
| R12 | Return: group 08, at acquisition cost, one item per kind, when that kind cost R$ 5,000 or more. Codes 01 (BTC), 02 (altcoins), 03 (stablecoins), 10 (NFT), 99 (others) | P&R 473 | VERIFIED |
| R13 | Monthly report by the investor for operations outside a Brazilian exchange, until June 2026: above R$ 30,000 in the month | IN RFB 1.888/2019; P&R 473 | VERIFIED |
| R14 | The same from July 2026, in the DeCripto: above R$ 35,000 in the month, due on the last business day of the following month | IN RFB 2.291/2025, arts. 5º, II and § 3º, 12, I, and 19, II | VERIFIED |

URLs: [Lei 8.981](https://www.planalto.gov.br/ccivil_03/leis/l8981.htm),
[Lei 9.250](https://www.planalto.gov.br/ccivil_03/leis/l9250.htm),
[Lei 9.430](https://www.planalto.gov.br/ccivil_03/leis/l9430.htm),
[Lei 14.754](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14754.htm),
[IN SRF 84/2001](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/14400),
[IN SRF 599/2005](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/15526),
[IN RFB 2.180/2024](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/136603),
[IN RFB 2.291/2025](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/147709),
[SC Cosit 214/2021](https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/122341),
[P&R IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf),
[P&R Lei 14.754](https://www.gov.br/fazenda/pt-br/acesso-a-informacao/perguntas-frequentes/tributacao-offshore/29-4-24-perguntas-e-respostas-offshores-lei-14-754-e-in-rfb-2-180.pdf),
[Agenda 30/06/2026](https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria/2026/junho/dia-30-06-2026).

The text of ADE Codar 16/2026 was read in a
[republication](https://www.legisweb.com.br/legislacao/?id=494933); the code and its legal basis
were confirmed in the official Agenda Tributária.

## Which rule is in force

- **2025 and 2026**: the rules above. MP 1.303/2025 would have ended the exemption and set 17.5%
  from 2026, but it lapsed on 8 October 2025
  ([ADC 67/2025](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/congresso/adc-67-mpv1.303.htm)).
  Planalto shows arts. 21 and 22 with the wording above, and P&R 2026 says the rules for crypto in
  Brazil did not change.
- **2027**: no law found that changes them, but a law published until 31 December 2026 still could.
  Results for 2027 onwards carry a warning.

## Requirements

- **FR-C01**: `b3-ir cripto ARQUIVO --ano N` reads a separate CSV. Columns: `data`, `tipo`,
  `ativo`, `quantidade`, `valor`, `taxas`, `local`, `novo_ativo`, `nova_quantidade`. `valor` is the
  total in reais before fees, not the unit price, so no digit is lost.
- **FR-C02**: Types: `compra`, `venda`, `troca` (gives `ativo`, receives `novo_ativo`) and
  `saldo_inicial` (total cost at the end of that day). Any other type is refused by name.
- **FR-C03**: `local` is required: `brasil`, `propria` (own wallet, no intermediary) or `exterior`.
- **FR-C04**: Rows with `exterior` are set apart, never taxed here, and make the result incomplete.
- **FR-C05**: Rows must go from the oldest to the newest. Same-day rows count in file order, since
  the average cost depends on it.
- **FR-C06**: A sale of more than the balance is refused: a purchase is missing.
- **FR-C07**: Each sale stands alone: gains are added, losses are shown and not offset (R4).
- **FR-C08**: Years before 2024 are refused. Until 2023 sales abroad had the same tax.
- **FR-C09**: The return gets the cost of each crypto at 31/12 with group and code. The code is
  given only for the names that P&R 473 lists.
- **FR-C10**: A note reminds of the monthly report when operations with `propria` or `exterior` go
  over the limit of the month.

## Decisions

- **Sales limit before fees.** Art. 22 speaks of the price of the sale, so the fee does not lower
  the total compared with R$ 35,000.
- **Above R$ 5 million: refused.** Art. 21, § 3º adds up sales in parts of "the same asset" until
  the end of the next year, but no text says if units of a crypto are the same asset (§ 4º only
  mentions shares). While all gains of the year and the one before are R$ 5 million or less, both
  readings give 15%. Past it, the program stops. Gains before an opening balance are not seen.
- **Tax under R$ 10 of code 4600 does not join tax of code 1897**, because art. 68 says "same code".
- **Own module of rules** (`domain/crypto_rules.py`) with the same `Rule` type of `rules.py`.

Rejected: a unit price column (loses digits); crypto rows in the CSV of the stock exchange (other
tax, other code, other columns); offsetting losses as on the stock exchange (forbidden by R4);
guessing abroad or Brazil from the name of the exchange.

## UNVERIFIED

- **Average cost.** The weighted average is written only for shares (IN SRF 84/2001, art. 16). It is
  used here by analogy, with art. 13 (assets bought in parts: the sum of the parts). Sales are
  flagged only when another method could give another cost: part of a balance bought at different
  prices.
- **Sales abroad and the R$ 35,000.** P&R 653, item 2, counts sales "in Brazil or abroad"; P&R 679
  counts only crypto kept or traded in Brazil. When only the sum with sales abroad goes over the
  limit, the gains are taxed (the more careful reading, from the more specific question), and the
  month is flagged.
- **Code of sales of April 2026.** The new code was in force before the due date (29/05/2026), but
  the Agenda of that day still lists only 4600. Code 4600 is used and flagged.
- **Rounding of the cents**, as in the rest of b3-ir.
- **Decentralized exchanges.** No text says if one is an "institution abroad". The investor chooses
  `propria` or `exterior`.

## Not computed

Crypto abroad (Lei 14.754/2023); crypto moved from abroad to Brazil; staking, mining, airdrops,
loans, donations, payments with crypto; network fees paid in crypto; sales in instalments; joint
property; late payment (see `b3-ir darf`, which only covers code 6015).
