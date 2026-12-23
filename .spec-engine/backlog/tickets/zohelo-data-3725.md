## Goal
State what one row is for the seven Silver entity tables that lack it, without changing their SQL.

## Requirements
- SI-06

## Files to change
- warehouse/models/bronze/sources.yml
- .spec-engine/audit/silver_facts.py
- .spec-engine/brownfield/silver/gaps.md

## New files
- none

## Scenarios
- S-SI-06-1 | Given an entity table whose source description says "One row per" | When the Silver audit script runs | Then the table is not listed under S5
- S-SI-06-2 | Given the seven tables | When only descriptions change | Then no entity SQL file changes, so no Silver table is recomputed

## Severity
cosmetic

## Blocked by
- none

## Context
Tables: biala_lista_masks, dbw_observations, eurostat_observations, gleif_reporting_exceptions, opendata_locations, opendata_organizations, opendata_people. The loaders hash the SQL file, so a comment there would recompute Silver from R2.

## Steps
1. Add a sentence "One row per ..." to each table description in sources.yml. Keys from the code: opendata_* entity and record_id; dbw_observations the SILVER_KEY in ingestion/to_bronze/gus_dbw/entities.py; eurostat_observations the unique_key in ingestion/to_bronze/eurostat/entities.py; gleif_reporting_exceptions LEI and exception category; biala_lista_masks one account mask of the flat file.
2. In silver_facts.py add the sources.yml description to the text searched for entity models.
3. Regenerate gaps.md with the script.

## Verify
gaps.md shows S5 missing 0; git diff shows no file under warehouse/entity/.

## Out of scope
Changing SQL, S4 (raw file hash), duplicate checks (separate ticket).
