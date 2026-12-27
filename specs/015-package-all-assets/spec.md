# Spec 015: crypto and investments abroad in the package and in the reminders

## Why

Crypto assets (specs/012) and investments abroad (specs/011) are computed apart from the B3
operations, each from its own CSV. The package for the accountant left both out, and the DARF
reminders left out the DARFs of crypto, so the investor had to send or remember them by hand.

## Requirements

- **FR-P01**: `b3-ir pacote`, `b3-ir calendario` and the same buttons on the page take these CSVs
  mixed with the other files, or alone. The kind is told by the header. The other commands do not
  change.
- **FR-P02**: The package of a year gains `cripto.txt`, `cripto_meses.csv` and
  `cripto_carteira.csv` when the year has crypto, and `exterior.txt`, `exterior_linhas.csv` and
  `exterior_bens.csv` when it has investments abroad. A table without rows is not written.
  `LEIA-ME.txt` lists them and says that the other files do not have these values.
- **FR-P03**: The reminders gain the crypto DARFs whose due date has not passed, with their own code
  (4600 or 1897) and "(criptoativos)" in the title. Investments abroad have no DARF.
- **FR-P04**: Without these CSVs, the package and the reminders are the same as before.
- **FR-P05**: What cannot be computed goes to the list of unsupported items: it is shown and makes
  the result incomplete (exit code 3). When nothing is left for the year, the error has the reason.
- **FR-P06**: Every warning of the two calculations, `UNVERIFIED` included, is in the `.txt` file,
  in `conferencia.csv` and in `relatorio.html`. There, the checks that are fine say that they only
  cover the B3 operations.

## Decisions

- **One module for both interfaces**: `own_files.py` moved out of `web/`; `crypto.py` and
  `foreign.py` give the results of each year, and the page only turns them into JSON.
- **Separate files**, not rows in the B3 tables: the taxes, codes and columns are different, and
  adding them up would suggest a single assessment.
- **Payments of crypto DARFs are not known.** The `darf_pago` row has no code and belongs to code
  6015. So a paid crypto DARF still gets a reminder until it is due, and one past due becomes "check
  if it was paid" in the checks, not an error.
- **`UNVERIFIED` in the reminder is a fixed sentence.** The warning itself may have amounts, and the
  calendar has none (specs/009, FR-Y08).
- **`UNVERIFIED` alone does not change the exit code** of `pacote`, as with the B3 operations.

## Not done

- Payments of crypto DARFs, with fine and interest.
- Crypto and investments abroad in the minimum tax, in the closing file of the year and in the guide
  of the return.
