## Goal
Prove that the weekly scheduled gus_dbw runs are green, with task text that matches the weekly rule.

## Requirements
- SD-DEC-07
- SD-SCH-03

## Files to change
- .github/backlog/epics/src-pls-002.yaml

## New files
- none

## Scenarios
- S-SD-DEC-07-1 | Given the schedule/observe task of gus_dbw | When the backlog is rendered | Then it asks for 3 green scheduler-started runs within 21 days
- S-SD-SCH-03-1 | Given three weekly slots | When the scheduler-started runs are listed | Then 3 successful full-dataflow runs of gus_dbw are linked in a comment

## Severity
none

## Blocked by
- none

## Context
The issue is generated from `.github/backlog/epics/src-pls-002.yaml` and still says "daily source, 7 days". `.github/backlog/stages.yaml` gives 21 days and 3 runs for weekly sources. The alert for the last gus_dbw full dataflow is open (#3865: the run of 22 Dec had no failed job when read on 23 Dec).

## Steps
1. Change the observe task in the epic file to the weekly rule (21 days, 3 runs).
2. After three scheduled slots, list the scheduler-started runs with the command in the issue and comment the links.
3. Close the alert issue when the runs are green.

## Verify
- `python ops/backlog_sync.py validate` passes
- the issue comment links 3 green runs

## Out of scope
- changing the schedule
- manual dispatches counting as evidence
