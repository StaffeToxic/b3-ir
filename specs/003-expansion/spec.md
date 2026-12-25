# Feature Specification: v0.3 expansion

**Feature Branch**: `feat/expansion-v0.3` | **Created**: 2026-12-25 | **Status**: Implemented, not released

**Input**: "Quero que expanda muito o b3-ir."

## Why these items

v0.2 only works for an investor who has every note since the first purchase, trades only
stocks, FIIs and ETFs, and pays on time. Each story removes one of those conditions. The
Receita/B3 calculator (ReVar) covers the spot market only, so options are a real gap.

## User stories

- **US1 — Right class for every fund (P1, done in the foundation)**. BDI 14 mixes ETFs with
  Fiagro, FI-Infra, FIP and FIDC, and fixed-income ETFs fell in the "*11 = FII" heuristic.
  Classes now come from B3's lists. BDR and Fiagro are computed; funds with their own tax
  rules are refused by ticker, with the reason, and the rest is still computed.
- **US2 — Start without the full history (P1)**. The investor states the position and the
  losses they had at a date and goes on from there. Ticker changes and capital returns keep
  the cost right.
- **US3 — Pay a late DARF (P1)**. Fine and interest for a payment date.
- **US4 — Options (P2)**. Premium trades, expiry and exercise, for holder and writer.
- **US5 — Understand and plan (P2)**. `explicar` shows how a month was computed, trade by
  trade with the legal source; `simular` shows the tax effect of a sale before making it.

## Out of scope

Futures, forwards (termo), short sale of shares, FI-Infra/FIP/FIDC, fixed-income ETFs,
capital gains abroad, network access at runtime.

## Requirements

Constitution I–VII apply to every item. A rule without a source in `legislacao/` is not
implemented: refuse, or flag `UNVERIFIED`.

## Contracts

New CSV rows (`data;tipo;ticker;quantidade;preco;custos;irrf`, optional column `novo_ticker`):

| tipo | ticker | quantidade | preco | meaning |
|---|---|---|---|---|
| `saldo_inicial` | asset | quantity held at the end of `data` | average price | opening position |
| `prejuizo_anterior` | `COMUM`, `DAY_TRADE` or `FII` (Fiagro included) | empty | loss amount (positive) | loss carried at the end of `data` |
| `troca_ticker` | old ticker | quantity received of the new one | empty | whole cost moves to `novo_ticker` (IN 1.585, art. 58, § 6º) |
| `restituicao_capital` | asset | empty | total amount received | reduces the cost (IN 1.585, art. 58, § 8º) |
| `vencimento` | option | quantity expired | empty | expiry without exercise (art. 60, § 3º) |
| `exercicio` | option | quantity of underlying shares | strike (`custos`: exercise fees) | exercise (art. 60, II and § 1º); `novo_ticker` = underlying |

New commands: `darf`, `explicar`, `simular`. Each lives in `src/b3_ir/commands/<name>.py` and
exposes `register(sub)`.

## Ownership (files each work package may change)

| Package | Files |
|---|---|
| A options | `domain/options.py`, `parsers/option_rows.py`, their tests |
| B ledger | `domain/positions.py`, `domain/assessment.py`, `domain/annual.py`, `parsers/csv_ops.py`, `inputs.py`, `cli.py` (loss chaining only), `web/server.py` (loss chaining only), their tests |
| C late DARF | `domain/late_payment.py`, `data/selic.csv`, `selic.py`, `scripts/atualizar_selic.py`, `commands/darf.py`, their tests |
| D explain | `domain/explain.py`, `domain/simulate.py`, `report/explain_text.py`, `commands/explicar.py`, `commands/simular.py`, their tests |

`rules.py`, `docs/regras-fiscais.md`, `commands/__init__.py` and `models.py` are shared:
append only. README, CHANGELOG and the web page are done at integration.
