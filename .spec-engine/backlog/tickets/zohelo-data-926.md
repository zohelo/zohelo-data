## Goal
Eurostat Bronze load finishes without worker crashes.

## Requirements
- OP-12
- OP-14

## Files to change
- ingestion/to_bronze/eurostat/entities.py
- ingestion/to_bronze/gus_bdl/entities.py

## New files
- none

## Scenarios
- S-OP-12-1 | Given a parent process that has started threads and open clients | When a worker pool is created | Then workers are spawned, not forked
- S-OP-12-2 | Given the datasets that crashed with SIGSEGV | When bronze load runs | Then they load or are rejected with a reason

## Severity
blocked-task

## Blocked by
- none

## Context
In the run of 22 Dec, bronze.load had 1324 failures with worker exit signal SIGSEGV and BrokenProcessPool, also when a dataset was retried alone. Both pools use the default fork method; warehouse/observations.py uses the spawn context because a forked copy of that state is not safe. That fork is the cause is inferred, not proven.

## Steps
- Use multiprocessing.get_context("spawn") as mp_context for every ProcessPoolExecutor in the two files.
- Make worker functions and arguments picklable.
- Run bronze load for a few crashed datasets (DEMO_R_MLIFE, EF_MP_TENURE) on a branch.

## Verify
- The trial annotations show no BrokenProcessPool.
- A full eurostat Bronze load ends without SIGSEGV.

## Out of scope
- Changing worker counts or memory limits.
