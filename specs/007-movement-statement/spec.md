# Feature Specification: every row of the B3 movement statement

**Feature Branch**: `feat/real-statement` | **Created**: 2026-12-25 | **Status**: Implemented (v0.5.0)

**Input**: issues 28 and 29. The statement ("Movimentação") mixes shares, subscriptions, securities
lending and fixed income. Rows without any effect on this tax were reported as not supported,
which marked almost every real result as incomplete, and an exercised subscription was left out.

## Requirements

- **FR-S01**: An exercised subscription adds the shares or fund units at the price paid (IN RFB
  1.585/2015, art. 58). Without a price in the row it is refused, with what to type in the CSV.
- **FR-S02**: The same event can be typed: `tipo` `subscricao`, quantity and price per share.
- **FR-S03**: The right's code gives the asset: ending 1 → 3, 2 → 4, 12 → 11. Any other is refused.
- **FR-S04**: Rows of the subscription cycle that change nothing (right received, request, receipt,
  not exercised, cancelled) are counted in one note, not refused. A sold right stays refused: its
  gain is taxed and the statement does not give the amount.
- **FR-S05**: Lending does not change the position. The settlement without a price that goes with
  it is not a missing trade, nor is the credit with a price that brings the shares back (same
  quantity, up to 5 days after a loan row). The fee ("Empréstimo" with a value and no unit price)
  and the refund ("Reembolso") are income of their own kinds: both reach the return and neither
  enters the monthly tax (IN RFB 1.585/2015, arts. 73 and 74). A loan row with a unit price, or a
  debit with a value, is not added up and gets a note.
- **FR-S06**: A transfer between brokers with both sides in the file changes nothing. One side only
  is refused, because the cost is unknown.
- **FR-S07**: Fixed income and Tesouro Direto rows are skipped with one note: the tax is
  withheld at source, or the income is exempt (LCI, LCA, CRI and CRA: IN RFB 1.585/2015, art. 55).
- **FR-S08**: A label b3-ir does not know is still refused.

## Evidence

Labels come from public readers of the same file and from the structure of a real statement,
without any of its data. Tests use made-up rows. Two sources disagree on whether the exercised row
has a price, hence FR-S01.

## Open points

- The shares are added on the exercise date, though they can only be sold after the receipt is
  converted. A sale in between would use a slightly different average, so the note says to check.
- On 31 December a receipt not yet converted goes in the return as a receipt.
