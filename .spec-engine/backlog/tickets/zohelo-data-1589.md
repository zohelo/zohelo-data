## Goal
Turn the gus_bdl weekly schedule into the steady-state refresh once the initial load is complete.

## Requirements
- SD-DEC-07
- SD-SCH-03

## Files to change
- ingestion/sources/gus_bdl.yaml
- .github/backlog/epics/src-pls-001.yaml

## New files
- none

## Scenarios
- S-SD-DEC-07-2 | Given the initial load is proven complete | When the declaration is read | Then gus_bdl has one weekly cron entry with filter refresh and no parallel_jobs
- S-SD-SCH-03-2 | Given the new entry | When run.py schedule --check runs | Then it reports 0 problems

## Severity
annoyance

## Blocked by
- #1588

## Context
The issue asks for a daily run. Owner decision O46 allows one run a week, so the slot stays `20 23 * * 2`. Today the entry runs the initial load with three parallel jobs.

## Steps
1. Set the entry to `{cron: "20 23 * * 2", run: "full dataflow: landing → bronze → silver → gold → portal", filter: "refresh"}`.
2. Replace the initial-load comment with the date and the completion issue.
3. Change the task text in the epic file from daily to weekly.

## Verify
- `PYTHONPATH=. python run.py schedule --check` reports 0 problems

## Out of scope
- removing the initial-load code
- more than one run a week
