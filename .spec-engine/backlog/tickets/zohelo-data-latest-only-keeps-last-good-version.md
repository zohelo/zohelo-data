## Goal
A rejected newest file must not delete the previously loaded rows of a latest-only source.

## Requirements
- BR-09
- BR-10
- BR-05
- BR-06

## Files to change
- ingestion/common/latest.py
- ingestion/common/lineage.py

## New files
- none

## Scenarios
- S-BR-09-1 | Given a latest-only table holding version A of an entity | When newer version B is rejected by the decoder and the prune runs | Then the rows of A are still in the table and the run shows a warning naming the entity
- S-BR-09-2 | Given the state after S-BR-09-1 | When version C loads | Then the rows of A are deleted and only C remains
- S-BR-09-3 | Given the state after S-BR-09-1 | When bronze.verify runs | Then it passes with A reported as kept, not as a superseded failure
- S-BR-09-4 | Given a source with several tables | When the newest file loads into one table only | Then each table is decided on its own

## Severity
data-loss

## Blocked by
- none

## Context
Found by reading the code on 23 Dec 2026, not reproduced in production. `bulk_bronze.load()` records a rejection and returns 0; `run.py` `_load_latest_only()` then prunes; `latest.keep_digests()` keeps the newest download by receipt, whether or not it loaded. `bronze.verify` passes because the newest file is rejected with a reason. An HTML error page answered with 200 for a `raw` or text file is one way in. The older file stays in Landing or Archive, so the rows can be reloaded by hand. This changes behaviour: the owner approves BR-09 first (questions.md Q1).

## Steps
1. In `latest.prune`, per table and per (area, entity): when none of the hashes of the newest download is in the table, remove nothing of that entity from that table and report it.
2. Apply the same rule in `lineage.check_latest_only`.
3. Emit a warning annotation listing the held-back entities.
4. Check the four scenarios with a local script on a throwaway in-memory or local catalog; commit no test files.

## Verify
- `ruff check ingestion` passes
- the script output for S-BR-09-1 to 4 is quoted in the pull request
- a Dev run of one latest-only source reports no new superseded rows

## Out of scope
- restoring rows already deleted
- changing how rejected files are recorded
- sources that keep every version
