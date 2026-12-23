## Goal
The NFZ contracts load stays under the publisher limit of 10 requests a second and recovers from HTTP 429.

## Requirements
- OP-12

## Files to change
- ingestion/to_landing/nfz_contracts/extract.py

## New files
- none

## Scenarios
- S-OP-12-7 | Given the API answers 429 with "maximum admitted 10 per 1s" | When the request is retried after at least one second | Then the entity is read
- S-OP-12-8 | Given a full extract | When it runs | Then no entity ends failed because of 429

## Severity
blocked-task

## Blocked by
- none

## Context
One of 48 open entities failed with HTTP 429. PAUSE_SECONDS is 0.3; the run was later cancelled. The limit is per IP and runners share addresses (inferred).

## Steps
- Check how many requests run at once; keep them one at a time.
- Raise the pause after a 429 for the rest of the run.

## Verify
- nfz_contracts landing extract is green.

## Out of scope
- Retry counts for other errors.
