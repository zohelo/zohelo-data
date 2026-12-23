## Goal
The heartbeat counts every dispatch of the last 24 hours, however many other runs there are.

## Requirements
- OP-08

## Files to change
- ops/scheduler_trigger.py

## New files
- none

## Scenarios
- S-OP-08-1 | Given more than 1000 pipeline runs in 24 hours with 40 scheduler dispatches among them | When heartbeat runs | Then it counts 40 and passes
- S-OP-08-2 | Given 39 scheduler dispatches | When heartbeat runs | Then it fails

## Severity
annoyance

## Blocked by
- none

## Context
GitHub returns at most 1000 runs for one filtered list. On 23 Dec the window held 1161 runs, so the heartbeat counted 38 and raised a false alert; filtered by event and actor there were 40.

## Steps
- In heartbeat_count add event=workflow_dispatch and actor=<HEARTBEAT_ACTOR> to the request parameters; keep the title check.
- Fail with a clear message if the filtered total is still above 1000.

## Verify
- Dispatch Ops script scheduler_trigger with argument heartbeat: the count matches the list filtered by actor.

## Out of scope
- The threshold of 40.
- Why only 40 of 48 expected dispatches happened.
