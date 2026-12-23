## Goal
Prove that every GUS BDL subgroup with data is in Landing.

## Requirements
- FE-13

## Files to change
- none

## New files
- none

## Scenarios
- S-FE-13-1 | Given the weekly initial load | When landing: inspect finishes with every subgroup checked | Then it reports missing 0
- S-FE-13-2 | Given inspect stops on its time budget | When the counts are recorded | Then the issue comment gives checked, not checked and the upper bound of missing, and the issue stays open

## Severity
none

## Blocked by
- none

## Context
Latest recorded check (8 Dec): 2423 subgroups listed, 2267 in Landing, only 308 compared, 15 of them missing. The inspect has not finished within its budget so far, so missing 0 may need the completeness evidence to change (questions.md Q9). The 22 Dec full dataflow failed on the website login (run 51127313246).

## Steps
1. Dispatch Pipeline, source gus_bdl, run `landing: inspect`, empty filter.
2. Read the annotation and comment the counts and the trend.
3. Close when missing is 0 with 0 not checked.

## Verify
- the linked annotation shows missing 0

## Out of scope
- changing the initial filter or parallel_jobs
