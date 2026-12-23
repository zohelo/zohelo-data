## Goal
Every source whose Pipeline run was cancelled or never re-run has one green run and its alert closed.

## Requirements
- OP-02
- OP-04

## Files to change
- none

## New files
- none

## Scenarios
- S-OP-04-1 | Given an alert whose run name has no green run since | When the run is started again and ends green | Then the alert is closed with a link to that run
- S-OP-02-1 | Given a source whose re-run fails | When the failure is read | Then the alert stays open with the new cause and a separate ticket is written

## Severity
blocked-task

## Blocked by
- #3774

## Context
Most open alerts come from runs cancelled by hand on 22 Dec, after the scheduler re-dispatched days of slots (#3810, fixed by #3814). Cancelled runs count toward the two catch-up attempts, so those weekly slots are not retried until their next cron time. The alerts in this group are the rows of issues.tsv that merge into #3798. Runs that failed once and were never repeated (for example #3626, eli_pl) are in the same group. Blocked by #3774 because full dataflows share the platform build.

## Steps
- List the alerts merged into #3798 in issues.tsv.
- Dispatch each run name once from main, a few at a time, within the catalog budget (check the cycle total first).
- Close every alert whose run ends green.
- For a new failure, record the cause on that alert and write its own ticket.

## Verify
- Each closed alert links a green run of the same run name.
- The cycle catalog total stays below 900,000.

## Out of scope
- Code changes.
- Sources blocked by an unreachable publisher (#3764).
