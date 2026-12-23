## Goal
Stop writing and reading the old _portal_catalog/v1/catalog.json.

## Requirements
- GP-30

## Files to change
- warehouse/build.py
- warehouse/catalog.py
- warehouse/publish.py
- portal/worker/src/index.js
- docs/published.md
- docs/operating.md
- docs/architecture/zohelo-data.md

## New files
- none

## Scenarios
- S-GP-30-1 | Given a successful prod build | When silver_gold.build ends | Then nothing is written under _portal_catalog/
- S-GP-30-2 | Given 06_published/v1/review/tables.json exists | When a signed-in user opens the catalog | Then the worker returns it
- S-GP-30-3 | Given tables.json is missing | When the catalog is requested | Then the worker answers 404

## Severity
cosmetic

## Blocked by
- none

## Context
Issues #1084 and #1130. The worker falls back to the old file only until the first gold.publish has written the new one. Confirm the new file exists before merging.

## Steps
1. Remove catalog.publish(), CATALOG_KEY and publish_skipped() if unused, and its two calls in build.py.
2. Remove CATALOG_PREVIOUS from the worker.
3. Update the three documents and the docstrings.

## Verify
Search finds _portal_catalog only in the portal index exclusion list; worker returns the catalog after deploy.

## Out of scope
Deleting the stored R2 object (owner action), the portal index exclusion, catalog.build() used by publish.
