## Goal
ZUS PSZ inspect either lists the published workbooks or says which page step found nothing.

## Requirements
- OP-12
- OP-21

## Files to change
- ingestion/to_landing/zus_psz/__init__.py

## New files
- none

## Scenarios
- S-OP-21-2 | Given the category page yields no links | When inspect runs | Then the annotation names the address, status and number of links seen
- S-OP-12-6 | Given the publisher lists workbooks | When inspect runs | Then periods_listed is above zero

## Severity
blocked-task

## Blocked by
- none

## Context
The last inspect listed 0 periods and 0 workbooks in every family. The cause is unknown (changed page or changed link pattern).

## Steps
- Add address, status and link count to the summary.
- Run inspect from a branch and compare with the page under BASE.
- Fix the discovery for what is seen; if the publisher no longer offers the files, record that on the issue.

## Verify
- zus_psz full dataflow is green, or the issue states the publisher no longer offers the data.

## Out of scope
- New data families.
