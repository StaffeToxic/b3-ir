# Spec 014: compare with the return file

Status: **reader not implemented**. The file can be obtained, but Receita Federal has not published
the layout of any exercise after 2023. Researched on 2026-12-26.

## Why

The investor has the numbers of b3-ir on one side and the return (pre-filled or already filled) on
the other, and compares them by eye. b3-ir could list the differences: cost of the assets at 31/12
of both years, dividends, JCP, FII income, exempt gains and the monthly variable income.

## Can the file be read?

| Question | Answer | Status | Source |
|---|---|---|---|
| Can the taxpayer get a `.DEC` of a return already sent? | Yes. e-CAC, "Meu Imposto de Renda", "Documentos e Arquivos (Cópia da Declaração)": a zip with the `.DEC` and the `.REC`, and separate PDFs | VERIFIED in a tutorial of a public body (March 2026), not in a text of Receita | [S5] |
| Does the program write a `.DEC` before the return is sent? | It writes a copy, "Ferramentas", "Cópia de Segurança", "Gravar", "Cópia da declaração para entrega à RFB". The text does not name the extension | VERIFIED (menu), UNVERIFIED (extension) | [S4], question 035 |
| Can the pre-filled return be downloaded as a file in 2026? | The two ways given for 2026 are starting it inside the program and inside the online service. The file downloaded in e-CAC appears only in the history of the service | VERIFIED that no download is described; UNVERIFIED that it is gone | [S3], [S4], question 028 |
| Is the `.DEC` plain text? | The 2023 layout describes records of fixed width that end in `0x0D 0x0A`, and mentions no encryption of the file | VERIFIED for exercise 2023 only | [S1] |
| Which character encoding? | The layout does not say | UNVERIFIED | [S1] |
| Is there a layout for exercises 2024, 2025 and 2026? | **Not published where Receita publishes them.** The list has 2016 to 2023. The download page of the program, which offers the 2024, 2025 and 2026 versions, links "Leiautes do programa" to that same list | VERIFIED on 2026-12-26 | [S1], [S2] |

The addresses with the pattern of the 2023 file answered 404 for 2024, 2025 and 2026.

### Why the 2023 layout does not serve for the later years

The asset record (27) changed size in three of the last four editions, and the control number at its
end moved with it:

| Exercise | Size of record 27 | What was added |
|---|---|---|
| 2019 | 1095 | |
| 2020 | 1110 | bank, type and CPF of the beneficiary |
| 2021 | 1110 | |
| 2022 | 1153 | group of the asset, among others |
| 2023 | 1174 | "traded on the exchange" and the trading code |

After 2023 the form changed again. Among other things, in 2025 the income and the tax paid came to be
informed in the asset, for investments abroad, and new asset codes were created [S6]. Nothing
published says where these fields went. A file whose record has 1174 characters would still not prove
that the fields inside it are in the same places.

## Decision

- **D-C1**: no `.DEC` reader. Every return a user would compare today (exercises 2024 to 2026) would
  have to be read from an old layout, by approximation. A cost read from the wrong place looks like
  a real difference, and the user could change a correct return because of it.
- **D-C2**: no reader for exercise 2023 alone. The layout allows it, but it would refuse every recent
  file, and it could be tested only with files made from the same document, never with a real one.
- **D-C3**: a comparison sheet (below) was considered and left out by the owner on 2026-12-26: the
  user would type every value, and the filing guide already shows each one with its field.

## Alternative not adopted: comparison sheet

b3-ir writes a CSV with its own values and an empty column. The user copies the values of the return
to that column, from the screen or from the PDF, and b3-ir lists the differences.

- **FR-C01**: `b3-ir comparar ENTRADAS... --ano N --modelo ARQUIVO.csv` writes one row per value of the
  filing guide (`domain/filing_guide.py`): `id;item;campo;b3_ir;declaracao`, the last one empty.
- **FR-C02**: `b3-ir comparar ENTRADAS... --ano N --planilha ARQUIVO.csv` recomputes the values of b3-ir
  and compares them with the column `declaracao`. The column `b3_ir` of the file is only for reading.
- **FR-C03**: rows are matched by `id` and `campo` only, never by a similar name. A row the user adds
  without `id` is something only the return has. An empty cell is "not checked", not zero.
- **FR-C04**: values up to R$ 0.01 apart are equal. Any other difference is listed with both values.
- **FR-C05**: a value b3-ir does not know (`GuideValue.amount` is `None`) is "no basis to compare".
- **FR-C06**: an unknown column, repeated row, wrong year or invalid number is refused, with the line.
- **FR-C07**: the sheet has no CPF, name or address, and nothing is kept.
- **FR-C08**: the page can do the same with an empty box beside each value of the filing guide.

Cost for the user: typing. In return, it works for every exercise, for the online service and for the
program, and depends on no format of Receita.

## Alternatives rejected

- **Read later files with the 2023 layout**: approximate reading, which the constitution forbids (I).
- **Find the positions from a real file**: it needs somebody's tax return, and one file does not show
  what the other cases look like. The result would not have an official source.
- **Take the layout out of the program of Receita**: the program was not downloaded or examined. Even
  if it has a description of the records, using it needs a check of its terms of use, and it is not a
  published layout.
- **Read the PDF of the return**: the PDF exists [S5], but no description of its structure was found,
  and there is no made-up specimen to test with. A long description may break lines and move columns.
  It can be reconsidered with a specimen without personal data.

## When to reopen

When Receita publishes the layout of the exercise in question. It can be asked for through the
access-to-information service (Fala.BR), which only the owner can do.

### Records needed, as in the 2023 layout

Kept so that the next layout can be compared with it. Positions start at 1, amounts have 13 digits,
the last 2 being cents. Valid for exercise 2023 **only**.

| Record | Size | Fields (first-last position) |
|---|---|---|
| `IR` header | | system 1-8, exercise 9-12, calendar year 13-16, program version 37-39 (`999` when made online) |
| `27` assets | 1174 | code 14-15, abroad 16, description 20-531, cost in the previous year 532-544, cost in the year 545-557, asset key 892-896, CPF/CNPJ 1042-1055, holder or dependent 1089, group 1101-1102, traded on the exchange 1144, trading code 1145-1164 |
| `83` exempt, type 2 | 52 | holder or dependent 14, code 26-29 (`20`: exempt gains on stocks), amount 30-42 |
| `84` exempt, type 3 | 144 | holder or dependent 14, code 26-29 (`9`: dividends), payer 30-43, amount 104-116, asset key 130-134 |
| `86` exempt, type 5 | 191 | holder or dependent 14, code 26-29 (`26`: others), payer 30-43, amount 104-116, description 117-176, asset key 177-181 |
| `88` exclusive, type 2 | 131 | holder or dependent 14, code 26-29 (`10`: JCP), payer 30-43, amount 104-116, asset key 117-121 |
| `40` variable income, month | 641 | month 14-15, results by market 16-353 (26 fields of 13), day-trade withholding 354-366, tax paid 367-379, withholding of Lei 11.033 380-392, net result common 432-444 and day trade 445-457, dependent 620 |
| `42` variable income, FII, month | 170 | month 14-15, net result 16-28, withholding in the month 97-109, tax paid 136-148, dependent 149 |

Points a future reader has to solve:

- Record 86 has all "other" exempt income. FII income can be told apart only by payer, by description
  or by the asset it points to.
- b3-ir does not have the CNPJ of companies and funds. The trading code of record 27, joined to the
  income by the asset key, would be the safe match. It was not found whether the key is always filled.
- The record of a dependent has to be left out or shown apart: b3-ir computes one person at a time.
- The layout describes the fields that may be negative (`NN`) as having the sign in the first
  position, but its table of formats is out of line. This has to be confirmed.

## Sources

Read on 2026-12-26.

- **[S1]** List of layouts and the 2023 one (2019 to 2022 are in the same place):
  <https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/dirpf>,
  <https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/documentos-tecnicos/dirpf/leiaute-dirpf-2023.pdf>
- **[S2]** Download of the program:
  <https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/download/pgd/dirpf>
- **[S3]** Pre-filled return, updated on 2026-03-26:
  <https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/preenchimento/declaracao-pre-preenchida>
- **[S4]** Perguntas e Respostas IRPF 2026, questions 028 and 035:
  <https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf>
- **[S5]** Tutorial of the Public Prosecutor's Office of Rio Grande do Sul, March 2026:
  <https://www.mprs.mp.br/media/areas/decbens/arquivos/tutorial_arquivos_irpf_ecac_25.pdf>
- **[S6]** Changes in the return, year by year:
  <https://www.gov.br/receitafederal/pt-br/assuntos/meu-imposto-de-renda/novidades/anos-anteriores>
