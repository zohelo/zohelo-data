## Goal
Add a script that works out from K1 to K6 which KPIs are published and which are draft, and reports every difference from the stored status.

## Requirements
- GP-06
- GP-32

## Files to change
- none

## New files
- ops/kpi_status.py

## Scenarios
- S-GP-32-1 | Given a KPI with EN and PL definitions, unit, subgroup, mapped source, metric and a settled licence | When the script runs | Then the KPI is listed as published
- S-GP-32-2 | Given a KPI whose only mapped sources have licence unresolved | When the script runs | Then the KPI is listed as draft with K6 named as the reason
- S-GP-32-3 | Given a KPI whose stored status differs from the worked-out one | When the script runs | Then it is printed with both values and no file is changed

## Severity
none

## Blocked by
- none

## Context
Owner decided on 22 Dec 2026 that a script derives the status. On commit 37f53622 the rule would publish 201 of 306 KPIs, against 7 today, which changes the public v1 files. This ticket only reports; the switch is a later ticket after question Q1. The rule to reuse is in .spec-engine/audit/gold_facts.py (K1-K6).

## Steps
1. Read the KPI list, mappings, source and licence lists through warehouse/seed_rows.py and the metric files under warehouse/semantic_models/kpi/.
2. Settled licence means a mapped source (kpi_measure, or a ready kpi_v2_map row) whose source row names a licence other than unresolved.
3. Print a table: kpi_key, stored status, worked-out status, first failed element; print totals.

## Verify
Run python -m ops.kpi_status: totals add to the number of KPIs, and every draft-by-rule KPI names an element. python -m ops.repo_check passes.

## Out of scope
Writing the status column, publishing, licence rows, zohelo.com and zohelo-bi.
