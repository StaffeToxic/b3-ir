# Feature Specification: declaration guide, year panel and DARF control

**Feature Branch**: `feat/declaration-guide` | **Created**: 2026-12-25 | **Status**: Implemented, not released

**Input**: guide to copy the declaration, charts of the year, paid DARFs, check before
filing, package for the accountant, simulation on the page.

## User stories

- **US1 — Copy the declaration**. Each value with the field it goes in, a ready description,
  a copy button and an "already filled in" mark.
- **US2 — See the year**. Result, exemption limit, loss balance and income per month.
- **US3 — Control DARFs**. Paid, due or overdue, with fine and interest for today.
- **US4 — Check before filing**. What is missing or looks wrong, the blocking items first.
- **US5 — Hand it to the accountant**. A zip with spreadsheets, each month's computation and
  a report to print.
- **US6 — Compare two sales**. Two scenarios side by side, computed by `simulate`.

## Requirements

- **FR-D01**: Field names come from one file per exercise (`src/b3_ir/data/dirpf/`), each with
  its official page and date. A name the manual does not settle is `UNVERIFIED` and says why.
- **FR-D02**: Numeric form codes are never shown: no official text lists them.
- **FR-D03**: Without a file for the exercise, the last names are used and the guide says so.
- **FR-D04**: A value b3-ir does not know is blank, never zero: the previous year of an opening
  position, and the tax paid for a DARF without a stated payment.
- **FR-D05**: The page keeps nothing. Payments typed on it are exported as `darf_pago` rows.
- **FR-D06**: Charts use no library, have a table with the same values, and leave out months
  that have not come yet.
- **FR-D07**: Every command and the page share `overview.py`, so the numbers cannot differ.

## Contracts

| `tipo` | `data` | `ticker` | `preco` | `custos` |
|---|---|---|---|---|
| `darf_pago` | payment date | month of the DARF, `AAAA-MM` | tax, without additions | fine plus interest |

`b3-ir declaracao` and `conferir` take `--ano` and `--formato texto|json`; `pacote` takes `--ano`
and `--saida`, and never overwrites a file. Exit code 3 while a blocking item is open.

Web: `POST /api/simular` (`cenarios`, up to two) and `POST /api/pacote` (`ano`), with the token,
the disclaimer and the files, like `/api/analisar`.

## Decisions

- **Report as HTML, not PDF**: the browser prints and saves it as PDF, with no new dependency.
- **Payment rows in the CSV, not browser storage**: the data stays in a file the user owns.
- **Out of scope**: a pre-filled file for the Receita program.
