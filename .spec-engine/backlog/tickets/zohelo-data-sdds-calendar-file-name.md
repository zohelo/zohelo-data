## Goal
Make the SDDS calendar fetch accept the current workbook file name and take the year from the workbook title.

## Requirements
- SI-20

## Files to change
- ingestion/to_landing/sdds_calendar/__init__.py
- ingestion/sources/sdds_calendar.yaml
- docs/sources/sdds_calendar.md

## New files
- none

## Scenarios
- S-SI-20-1 | Given the page links sdds_kalendarz_upowszechniania_danych_w_23-12-2026.xlsx with B1 naming year 2026 | When landing.inspect runs | Then it lists calendar_2026 and reports no problem
- S-SI-20-2 | Given a workbook updated in December 2026 whose B1 names 2027 | When landing.extract runs | Then it lands as calendar_2027
- S-SI-20-3 | Given two linked workbooks whose B1 names the same year | When landing.inspect runs | Then the run fails as ambiguous
- S-SI-20-4 | Given a linked workbook whose B1 does not name a year | When landing.inspect runs | Then the run fails and nothing is landed

## Severity
blocked-task

## Blocked by
- none

## Context
Pipeline run 51185432815 (22 Dec) failed: 5 workbooks listed, no calendars, calendar_2026 held. The page on 23 Dec linked sdds_kalendarz_upowszechniania_danych_w_23-12-2026.xlsx; the pattern FILE requires a year before the date. The Bronze guard already reads the title "SDDS Kalendarz Upowszechniania Danych w <year> r." in B1 of sheet "Spis tablic".

## Steps
1. Widen FILE to match the name without a year or underscores.
2. In discover, download each matching workbook once (same client and pause as today) and read B1 with ingestion/common/xlsx_cells.py cells().
3. Build calendar_<year> from the title; update the comments in the yaml and the source page.

## Verify
Dev run of landing.inspect shows calendars ["calendar_2026"]; then landing.extract and bronze.verify are green.

## Out of scope
Silver and Gold models, other sources, retrying old failed runs.
