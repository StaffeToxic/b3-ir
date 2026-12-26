# Feature Specification: minimum tax on high incomes (IRPFM)

**Feature Branch**: `feat/minimum-tax` | **Created**: 2026-12-25 | **Status**: Implemented (v0.4.0)

**Input**: issue 7. From calendar year 2026, who receives more than R$ 600 mil in a year owes a
minimum tax (Lei 9.250/1995, art. 16-A, included by Lei 15.270/2025).

## User story

Someone near R$ 600 mil a year wants to know, before December ends, how much of it comes from B3
and whether there will be extra tax. b3-ir fills in the B3 part; the person types the rest.

## Requirements

- **FR-M01**: Base = B3 part (net gains, exempt share gains, dividends, JCP) + other income typed
  by the user − dividends the law leaves out (art. 16-A, § 1º, XII).
- **FR-M02**: FII and Fiagro income is left out (§ 1º, V, "i" and "j"), and the answer says so.
- **FR-M03**: Rate: zero up to R$ 600 mil, 10% from R$ 1,2 million, a straight line between (§ 2º).
- **FR-M04**: Tax already paid is deducted, never below zero (§§ 3º and 4º); then the 10% withheld
  on dividends, which may leave an amount to get back (§§ 5º and 6º).
- **FR-M05**: The reduction for the tax paid by the company (art. 16-B) needs its balance sheet:
  it is not computed, and the answer says that the tax may be lower.
- **FR-M06**: Years before 2026 are refused.
- **FR-M07**: The result is always an estimate, marked `UNVERIFIED` while the points below last.

## Points the law leaves open

| Point | What b3-ir does |
|---|---|
| Net gains before or after offsetting losses | After: it is the amount taxed each month |
| Share gains exempt up to R$ 20 mil a month | Included: § 1º, XI keeps income from shares |
| Dividend withholding is not in the B3 statement | Estimated by art. 6º-A; the user can type the real one |

## Contracts

`b3-ir imposto-minimo ENTRADAS --ano AAAA [--outros-rendimentos] [--imposto-ajuste]
[--outros-impostos] [--dividendos-fora] [--irrf-dividendos] [--formato texto|json]`. Exit code 3
when the result is `UNVERIFIED` or a row was refused.

Web: `POST /api/minimo` with `ano` and `valores`, like `/api/simular`.
