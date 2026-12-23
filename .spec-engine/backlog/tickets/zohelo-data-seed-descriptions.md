## Goal
Describe the three seeds that have no description.

## Requirements
- SH-01
- SH-11
- SH-15
- SH-22

## Files to change
- warehouse/seeds/_seeds.yml
- .spec-engine/brownfield/shared/gaps.md

## New files
- none

## Scenarios
- S-SH-11-1 | Given seed dimension | When _seeds.yml is read | Then it has a description
- S-SH-15-1 | Given seed frequency | When _seeds.yml is read | Then it has a description
- S-SH-22-1 | Given seed sex | When _seeds.yml is read | Then it has a description

## Severity
cosmetic

## Blocked by
- none

## Context
Mandatory element E1; .spec-engine/brownfield/shared/gaps.md lists dimension, frequency and sex.

## Steps
1. Add an entry with a one-sentence description for each seed.
2. Regenerate gaps.md with .spec-engine/audit/shared_facts.py.

## Verify
gaps.md shows E1 missing 0; dbt parse passes.

## Out of scope
Changing seed rows.
