## Goal
The SDDS calendar source finds the current calendar workbook and, when it cannot, names what it saw.

## Requirements
- OP-12
- OP-21

## Files to change
- ingestion/to_landing/sdds_calendar/__init__.py

## New files
- none

## Scenarios
- S-OP-21-1 | Given no listed workbook matches the calendar pattern | When inspect runs | Then the annotation lists the listed file names
- S-OP-12-5 | Given the page lists one workbook for a calendar year under its current name | When inspect runs | Then that year is found

## Severity
blocked-task

## Blocked by
- none

## Context
On 23 Dec, on main with the 9 Dec name fix (b5c98484), inspect listed 5 workbooks and matched none, while calendar_2026 is already held. The current file names are not in the run output.

## Steps
- Add the listed file names to the inspect summary and run inspect from a branch.
- Widen FILE to the name seen; keep the rule that two links for one year fail.

## Verify
- sdds_calendar full dataflow is green and reports calendars ["calendar_2026"] or newer.

## Out of scope
- Other workbooks on the page.
