## Goal
Get a written answer from NBP on whether its rates may be shown publicly with attribution.

## Requirements
- SD-REG-04
- SD-LIC-01

## Files to change
- none

## New files
- none

## Scenarios
- S-SD-LIC-01-1 | Given no answer from NBP | When data is published | Then no NBP row reaches a published file
- S-SD-REG-04-1 | Given NBP answers | When the owner pastes the reply in the issue | Then the reply is quoted in a comment

## Severity
blocked-task

## Blocked by
- none

## Context
Owner action; only the owner can write to NBP. The e-mail text is in the issue. The licence key of source `nbp` is `unresolved`.

## Steps
1. Owner sends the e-mail to the NBP contact address.
2. Owner pastes the reply as a comment and closes the issue.

## Verify
- the issue holds a comment quoting the reply

## Out of scope
- changing the register (#1584)
