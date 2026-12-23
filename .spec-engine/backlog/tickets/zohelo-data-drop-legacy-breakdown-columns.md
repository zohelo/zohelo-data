## Goal
Drop the unused breakdown_json and breakdown_label_json columns from the per-block series tables.

## Requirements
- GP-31

## Files to change
- warehouse/observations.py
- docs/model.md

## New files
- none

## Scenarios
- S-GP-31-1 | Given a series table with the legacy columns and no non-null value in them | When gold.observations runs | Then the two columns are removed and the row count is unchanged
- S-GP-31-2 | Given a series table that still holds a non-null legacy value | When gold.observations runs | Then the columns stay and the run reports the table
- S-GP-31-3 | Given a new series table | When it is created | Then it has no legacy column

## Severity
cosmetic

## Blocked by
- none

## Context
Issue #3649 done-when: no breakdown_json column left in Gold. observations.py LEGACY_COLUMNS and evolve() keep them until every block is rewritten. Whether all blocks are rewritten was not checked.

## Steps
1. In evolve(), when a legacy column exists and holds only nulls, delete it with the Iceberg schema update.
2. Report tables that still hold values.
3. Update the module comment and docs/model.md.

## Verify
Dev trial on a copy with legacy columns; after the weekly run the catalog shows no breakdown_json column on gold.*_series.

## Out of scope
Rewriting blocks, gold_stage build stages (they keep the JSON), published schemas.
