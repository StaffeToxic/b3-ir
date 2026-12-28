# Spec 010: short guides on the site

## Why

People search for one question ("vendi menos de R$ 20 mil, pago imposto?") before they look for a
program. A short page answers it and shows where to do the calculation.

## Requirements

- **FR-G01**: Each guide is a fragment in `browser/guides/`, built into `guias/<name>.html`. The first
  paragraph answers the question, and it is also the description shown by search engines.
- **FR-G02**: Every rule comes from `docs/regras-fiscais.md` and every field name from
  `src/b3_ir/data/dirpf/`, except those of investments abroad (`src/b3_ir/report/foreign_text.py`) and
  the crypto codes (`src/b3_ir/domain/crypto_rules.py`). Each guide links its official sources. A point
  marked UNVERIFIED in the repository is described as a point without an official answer.
  The guide on how to get the files follows the help pages of B3, with the date they were read.
- **FR-G03**: Every example with an amount of tax is computed by b3-ir in a test.
- **FR-G04**: The pages have no script, ask nothing and load nothing. They work offline with the rest
  of the site and open in another tab, so the results on the screen are kept.
- **FR-G05**: Only the site has the guides. The installed page does not change.
- **FR-G06**: `CHECKED` in `browser/build.py` is the date the guides were compared with the law. It
  changes only after a new comparison, at least when the fields of a new year are added.
