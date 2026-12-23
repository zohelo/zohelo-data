## Goal
Add a warning test that lists every dim_measure dataset_key with no dim_dataset row.

## Requirements
- GP-29

## Files to change
- warehouse/models/gold/_gold.yml

## New files
- none

## Scenarios
- S-GP-29-1 | Given a measure whose dataset_key has no dim_dataset row | When the Gold build runs | Then the test warns with the count and the build still publishes
- S-GP-29-2 | Given all keys present | When the Gold build runs | Then the test passes

## Severity
annoyance

## Blocked by
- none

## Context
The issue records 14 orphan keys from an earlier trial, so an error-level test would stop the build. Aligning the keys is a follow-up once the warning names them.

## Steps
1. On poc_dim_measure.dataset_key add a relationships test to ref('dim_dataset') field dataset_key with config severity warn.
2. Run a Dev trial selecting dim_dataset and dim_measure and their parents.
3. Record the orphan keys on the issue.

## Verify
The test appears in run_results with pass or warn; the orphan list is on the issue.

## Out of scope
Changing dim_dataset or dim_measure SQL; raising severity to error.
