## Goal
Check the grain for duplicates on the four Silver tables whose loaders pass an empty key.

## Requirements
- SI-03

## Files to change
- ingestion/to_bronze/mf_biala_lista/entities.py
- ingestion/to_bronze/gleif/entities.py
- .spec-engine/audit/silver_facts.py

## New files
- none

## Scenarios
- S-SI-03-1 | Given a Bronze file where two rows share LEI and exception category | When gleif_reporting_exceptions is applied | Then the entity is rejected and the earlier rows stay
- S-SI-03-2 | Given a loader that passes an empty unique key for a table | When the Silver audit script runs | Then the table is listed under S2

## Severity
wrong-numbers

## Blocked by
- none

## Context
biala_lista_masks and biala_lista_taxpayer_hashes (SILVER in mf_biala_lista/entities.py) and gleif_relationships and gleif_reporting_exceptions (FILES in gleif/entities.py) declare key (). The audit script counts S2 as met when any loader of the source passes unique_key, so it reports 0 missing. Whether duplicates exist today was not checked.

## Steps
1. In a Dev run count repeated rows for the intended keys: masks account_mask; hashes hash_sha512; relationships child_lei, parent_lei, relationship_type; exceptions lei, exception_category.
2. For a table with no repeats add the key. For a table with repeats, stop for that table and record the counts on the issue.
3. If the hash list does not fit the 8 GB check, set unique_max_rows and record it.
4. Make silver_facts.py look at the key per table, not per source.

## Verify
The Dev counts are on the issue; the next load of each source passes; the audit script reports the true S2 count.

## Out of scope
Changing entity SQL, de-duplicating data.
