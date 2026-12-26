# Feature Specification: sale of subscription rights

**Feature Branch**: `feat/subscription-rights` | **Created**: 2026-12-25 | **Status**: Implemented (v0.6.0)

**Input**: the sale of a right was refused, or, for fund rights in the bundled catalog (such as
ALZR12), taxed at 20% as if it were a fund unit.

## Decision

- **Rule**: 15% on the net gain, without the R$ 20 mil exemption, for rights of both shares and
  FIIs sold on the exchange (Solução de Consulta Cosit 166/2021, DOU 29/09/2021, read at
  https://normasinternet2.receita.fazenda.gov.br/#/consulta/externa/120739; only the summary was
  read, not the full opinion). It applies IN RFB 1.585/2015, arts. 56 to 59.
- **Losses**: a trade of art. 58, so art. 64 puts it with the common gains and losses, not with
  those of FIIs. Day trade follows art. 65.

## Requirements

- **FR-D01**: Codes ending in 1, 2 and 12 are rights, and so is every catalog row marked `DIR`.
  Another class in the catalog wins (BRGE12 is a share). A right of a refused fund is refused.
- **FR-D02**: A right sold without a purchase came for free and costs zero (art. 58, § 7º, III),
  with a warning. A bought one uses the average cost.
- **FR-D03**: The sale does not count for the R$ 20 mil limit of shares.
- **FR-D04**: "Cessão de Direitos" in the statement is refused unless a trade of the same right,
  up to 10 days apart, is in another file, because its value may be missing.
- **FR-D05**: Rights not sold never show in the portfolio. If they were bought, a warning gives the
  amount left out.

## Open points

- Market value as the cost of a free right (art. 58, § 3º, IV) was not confirmed. Zero never
  understates the tax.
- The ruling does not name Fiagro: its rights get the same rule, marked UNVERIFIED.
- Sales outside the exchange are not covered by the ruling, nor by b3-ir.
- The cost of a bought right that is exercised is not added to the asset.
