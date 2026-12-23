## Goal
A platform build on main is green and the gold observations and publish steps run after it.

## Requirements
- OP-16
- OP-17
- OP-03

## Files to change
- none

## New files
- none

## Scenarios
- S-OP-16-1 | Given main with 92d711f7 or later | When a platform build runs | Then no out-of-memory error, no failed seed commit and no failing test
- S-OP-17-1 | Given a commit answered with HTTP 429 | When the build retries | Then the node succeeds or the run fails naming it

## Severity
blocked-task

## Blocked by
- none

## Context
The builds on 23 Dec failed (https://github.com/zohelo/zohelo-data/actions/runs/51245008738): 453 passed, 3 errors (gtfs_krakow_service_days out of memory at 9.3 GiB, seeds release_calendar and release_kpi HTTP 429), 3 failing tests (mrirw_zsrir period_start empty in 36 rows, mrirw_zsrir uniqueness, owid_observations_charts), 199 skipped. Commit 92d711f7 (#3876) addresses these; no platform build had run since. The weekly slot is Sunday 27 Dec 09:41 UTC. Gold observation alerts #3541, #3658, #3666, #3667 wait on this.

## Steps
- Start the platform build once (or use the 27 Dec run).
- If green, re-run gold observations for gus_bdl, eurostat, gus_dbw, gus_psr2020.
- Close #3774 and the gold alerts with the run links.
- If any node fails, write one ticket per cause.

## Verify
- The build run is green.
- Each of the four gold observation runs is green.

## Out of scope
- Changing models unless the run fails.
