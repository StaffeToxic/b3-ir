# Spec 009: from one year to the next, and reminders

## Why

The manual CSV already accepts opening positions and prior losses, but the investor had to
compute and type them. The due date of a DARF was only on the screen.

## Requirements

- **FR-Y01**: `b3-ir fechar --ano N` and the page write a manual CSV with the state at 31/12/N:
  positions with their unit cost, loss balances and tax below the minimum of the DARF.
- **FR-Y02**: Computing year N+1 from that file and the files of N+1 gives the same result as
  computing it from the whole history. The unit cost keeps every digit for that reason.
- **FR-Y03**: A year that is not over, or that ends before a balance stated by the investor, is
  refused.
- **FR-Y04**: Open options do not fit the format: they are named, bought or written. Rights bought
  and still open are named too. Items left out of the calculation are said to affect the balance.
- **FR-Y05**: The CSV accepts `imposto_acumulado`: tax below the minimum of the DARF at the end of
  a month (Lei 9.430/1996, art. 68, § 1º). It joins the tax of the next month.
- **FR-Y06**: Withheld tax does not go to the next year (specs/001): the file does not have it.
- **FR-Y07**: Settlements up to 6 days after a stated balance get a note instead of being reported
  as missing sales: trades of the last days of the year settle in the next one.
- **FR-Y08**: `b3-ir calendario` and the page write an iCalendar file (RFC 5545) with the DARFs still
  to be paid on time, with alarms 5 days and 1 day before. It has no amounts, because calendars are
  usually synchronized with an online service.
