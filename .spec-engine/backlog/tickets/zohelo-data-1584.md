## Goal
Record the NBP terms and attribution in register entry PLG-001.

## Requirements
- SD-REG-04
- SD-LIC-01

## Files to change
- ingestion/register/plg-001.yaml
- warehouse/seed_rows/source/_shared.csv

## New files
- none

## Scenarios
- S-SD-REG-04-2 | Given NBP allows publication | When the entry is updated | Then licence.notes starts with Terms:, has the URL and an Attribution: sentence, and the blocker about reuse terms is gone
- S-SD-LIC-01-2 | Given NBP does not allow publication | When the entry is updated | Then the source licence key stays unresolved

## Severity
blocked-task

## Blocked by
- #1583

## Context
licence.notes today: terms not established, footer "All rights reserved" (read 22 Dec 2026).

## Steps
1. Write licence.notes from the NBP reply.
2. If publication is allowed, point the nbp row of `_shared.csv` at a licence key recorded in the licence seed rows, and remove the blocker.

## Verify
- `python -m ops.repo_check` passes

## Out of scope
- publishing to zohelo.com or bi.zohelo.com
