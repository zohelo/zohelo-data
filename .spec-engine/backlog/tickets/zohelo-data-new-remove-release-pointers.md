## Goal
The portal no longer reads the retired release and landing pointer files.

## Requirements
- DP-25
- DP-17

## Files to change
- portal/app/src/services/lakehouse/releaseCatalog.ts
- portal/app/src/services/lakehouse/landingCatalog.ts
- portal/app/src/services/lakehouse/index.ts
- portal/app/src/store/slices/lakehouseSlice.ts
- portal/app/src/services/lakehouse/nativeLandingCatalog.ts
- portal/app/src/services/lakehouse/lakehouseBridge.ts

## New files
- none

## Scenarios
- S-DP-25-1 | Given the portal loads | When the catalog refreshes | Then no request for current-release.json, business-catalog.json or current-landing.json and no "Legacy/unversioned catalog" message
- S-DP-17-1 | Given the storage tree | When the user opens Landing and the layers | Then browsing and previews work as before

## Severity
cosmetic

## Blocked by
- none

## Context
Nothing on main writes these pointers; the two modules (about 1,800 lines) are still called from refreshLakehouseCatalog. The native catalog and the bridge import helpers (DownloadBudget, sha256Hex) from releaseCatalog.ts: keep those.

## Steps
- Trace every import of the two modules.
- Move the shared helpers and types to a small module, then remove the calls and the code only the pointer readers use.

## Verify
- Lint, typecheck, build and accessibility pass.
- Portal preview: file tree and one query on a published dataset work.

## Out of scope
- Changing the native catalog or the SQL resolver behaviour.
