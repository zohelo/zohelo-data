## Goal
Merges to main are squash-only and both checks are required.

## Requirements
- OP-33

## Files to change
- none

## New files
- none

## Scenarios
- S-OP-33-1 | Given the owner has changed the settings | When the two verify commands run | Then they show only squash and both checks

## Severity
annoyance

## Blocked by
- none

## Context
Still not set on 23 Dec: all three merge methods are allowed and only check is required. check-portal runs only when portal files change, so confirm a skipped job does not block other pull requests.

## Steps
- Owner: Settings, Pull Requests: allow squash merging only. Settings, Rules, main: require check and check-portal.
- Verify and close.

## Verify
- gh api repos/zohelo/zohelo-data --jq '[.allow_merge_commit,.allow_rebase_merge,.allow_squash_merge]' gives [false,false,true].
- gh api repos/zohelo/zohelo-data/rules/branches/main lists check and check-portal.

## Out of scope
- Other repositories.
