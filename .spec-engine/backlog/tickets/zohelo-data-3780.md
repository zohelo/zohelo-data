## Goal
A TED day whose pages repeat a notice is read again and lands only when every notice is present once.

## Requirements
- OP-12

## Files to change
- ingestion/to_landing/ted_notices/extract.py

## New files
- none

## Scenarios
- S-OP-12-3 | Given pages that hold 440 rows with 439 distinct numbers for a total of 440 | When the day is fetched again and the second read is complete | Then the day lands
- S-OP-12-4 | Given three reads that all repeat a notice | When extract ends | Then it fails for that day and nothing incomplete is stored

## Severity
blocked-task

## Blocked by
- none

## Context
fetch_day raises when distinct publication numbers differ from the total. Days 7 and 8 Dec 2026 have failed this way since, on every run. Page order may be unstable (inferred).

## Steps
- Check the TED search API documentation for a stable sort order and request it if it exists.
- Retry the whole day up to 3 times when rows or distinct numbers differ from the total.
- Keep the final check unchanged.

## Verify
- ted_notices landing extract is green and both days are in Landing.

## Out of scope
- Accepting a day with a missing notice.
