## Goal
mf_state_budget completes a full run after the redirect fix, within its inspect time limit.

## Requirements
- OP-12
- OP-36

## Files to change
- none

## New files
- none

## Scenarios
- S-OP-36-3 | Given main with 00f0d98f | When mf_state_budget full dataflow runs | Then extract raises no RecursionError
- S-OP-12-9 | Given the same run | When landing.inspect runs | Then it ends inside 60 minutes

## Severity
blocked-task

## Blocked by
- none

## Context
The one failed run had an inspect that passed 60 minutes and an extract with RecursionError (fixed by 00f0d98f, #3878). It has not run since.

## Steps
- Dispatch the full dataflow once.
- If inspect times out again, write a ticket with the measured time per step.

## Verify
- The run is green and the alert is closed.

## Out of scope
- Raising the time limit before measuring.
