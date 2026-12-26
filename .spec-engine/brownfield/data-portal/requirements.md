# Data portal: behaviour specification

Module: the signed-in web app at data.zohelo.com. Scope: `portal/` and `.github/workflows/deploy-portal.yml`.
Audit state: origin/main on 23 Dec 2026, read from code; the portal was not opened. Tags: observed or inferred.
Owner, 22 Dec 2026 (confirmed): the portal keeps file browsing, SQL and saved queries.

## DP-01 Only allowed accounts read data `observed`
- Given a request for data
- When it reaches the API
- Then it needs a verified Cloudflare Access identity whose email is on the allowed list, else 401 or 403; `/health` answers first with the caller's own email and no data

Evidence: `portal/worker/src/index.js` `authorize()`, `portal/cloudflare_setup.py`.

## DP-02 Read only `observed`
- Given any request
- When its method is not GET, HEAD or OPTIONS
- Then it is refused with 405

Evidence: `index.js`.

## DP-03 Downloads by short-lived signed link `observed`
- Given a file a user opens
- When the app asks for it
- Then it gets a signed link, mode open or download, that lasts at most 180 s when issued (600 s accepted)

Evidence: `index.js` `/r2/object/`.

## DP-04 Browse files and query them in the browser `observed`
- Given a signed-in user
- When they use the portal
- Then they browse stored files and run SQL on them with DuckDB in the browser

Evidence: `portal/app`, `services/duckdb`, `services/engine`.

## DP-05 Features inherited from Duck-UI `observed`
- Given the app derived from Duck-UI
- When extras are decided
- Then file browsing, SQL and saved queries stay; profiles, charts and outside database connections are removed (#3751)

Evidence: owner decision 22 Dec 2026.

## DP-06 Calls come only from known origins `observed`
- Given a request with an Origin header
- When it is not the portal domain, a pages.dev preview or localhost:5173
- Then it is refused

Evidence: `index.js`.

## DP-07 File listing over the storage buckets `observed`
- Given a list or metadata request
- When it asks by parent, name or type
- Then the answer comes from the published index, paged by at most 1000, and a file can be read whole or by byte range (206, 416)

Evidence: `index.js` `/drive/v3/files`.

## DP-08 Catalog and published data routes `observed`
- Given a request for the catalog or a published dataset
- When the path is on the allow list
- Then the review table list is served, falling back to `_portal_catalog/v1/catalog.json`; other published paths are refused; errors are a generic 500

Evidence: `index.js`, #1130.

## DP-09 The file index is rebuilt safely `observed`
- Given the `serving.refresh_index` activity
- When it runs
- Then it publishes a sharded index under `_portal_index/v1/` only when the inventory changed, fails if more than 3 tables or 10 percent are missing, waits out throttling within 600 s, and prunes old versions

Evidence: `portal/publish_index.py`, `portal/portal.yaml`.

## DP-10 Catalog tables show as layer folders `observed`
- Given catalog tables
- When indexed
- Then they appear under bronze, silver or gold by table name, without dbt temporary tables; internal prefixes are hidden

Evidence: `publish_index.py`.

## DP-11 Deploy publishes only with sign-in enforced `observed`
- Given a change to the app, worker or setup on main
- When Deploy portal runs
- Then it builds, applies Access (one-time PIN, 24 h session) and the storage bindings, rotates the link signing key, deploys, checks that sign-in is enforced and records a release

Evidence: `deploy-portal.yml`, `cloudflare_setup.py`.

## DP-12 Start page and navigation `observed`
- Given the portal opens
- When the user navigates
- Then a sidebar, data explorer and workspace tabs are shown, with a command palette (Ctrl or Cmd K) for new tab, settings, theme, tabs, tables and saved queries, and a drawer on narrow screens

Evidence: `pages/Home.tsx`, `components/layout`, `components/command-palette`.

## DP-13 SQL editor `observed`
- Given a SQL tab
- When the user runs all or selected SQL
- Then results show in a grid with sort, filter, search, column picker and statistics; the run can be cancelled, explained, or saved; a notice shows when rows are cut at the limit

Evidence: `components/workspace/SqlTab.tsx`, `components/editor`, `components/table`.

## DP-14 Export of results `observed`
- Given a result
- When the user exports
- Then CSV, JSON, Parquet or Excel is downloaded or saved to a folder

Evidence: `components/table/DuckUItable.tsx`.

## DP-15 Saved queries and history stay in this browser `observed`
- Given a query
- When saved or run
- Then it is kept in IndexedDB under one silent local record

Evidence: `services/persistence`, `store/slices/querySlice.ts`, `components/saved-queries`.

## DP-16 Published datasets load when SQL names them `observed`
- Given SQL that names a published dataset
- When it runs
- Then the file is downloaded once, checked by SHA-256, within a 512 MiB budget

Evidence: `services/lakehouse/sqlReferenceResolver.ts`, `lakehouseBridge.ts`.

## DP-17 Lakehouse browser `observed`
- Given the data explorer
- When the user opens the storage tree
- Then Landing folders and Bronze, Silver, Gold and Archive layers are browsable, with previews limited in size and rows, and limits on metadata scans

Evidence: `components/explorer/LakehouseExplorer.tsx`, `services/lakehouse/nativeLandingCatalog.ts`.

## DP-18 Data catalog panel `observed`
- Given the published catalog
- When the user opens it
- Then metrics, tables and Bronze sources can be searched, with columns, tests, lineage "Built from" and "Used by", and the generation time

Evidence: `components/catalog/CatalogPanel.tsx`, `services/lakehouse/dataCatalog.ts`.

## DP-19 File explorer tab `observed`
- Given a file path
- When the user browses
- Then breadcrumbs, folder filter, open or download by signed link and copy path are available

Evidence: `components/workspace/R2ExplorerTab.tsx`, `R2LakehouseBrowser.tsx`, `R2ExplorerLauncher.tsx`.

## DP-20 Import from files, address or local folders `observed`
- Given data outside the platform
- When the user imports it (up to 3 GB, with preview) or mounts a local folder
- Then it can be queried in the browser only

Evidence: `FileImporter.tsx`, `FolderBrowser.tsx`, `lib/fileSystem`. Kept or not is open (questions.md).

## DP-21 Settings `observed`
- Given the settings tab
- When changed
- Then memory limit (256 to 16384 MB), maximum result rows (1,000 to 50,000,000, default 1,000,000) and theme apply

Evidence: `SettingsTab.tsx`, `components/theme`.

## DP-22 Failures stay inside a tab `observed`
- Given a tab that throws
- When it renders
- Then a fallback shows in that tab and the rest keeps working

Evidence: `WorkspaceTabs.tsx`.

## DP-23 Recovery of old review input `observed`
- Given `?view=review`
- When opened
- Then locally stored review input can only be copied or downloaded

Evidence: `ReviewDecisionsTab.tsx`, `lib/businessReview*.ts`.

## DP-24 Old installations are cleaned up `observed`
- Given a browser with the old service worker or stored cloud credentials
- When the portal loads
- Then the worker is retired and the credential store deleted

Evidence: `public/sw.js`, `services/persistence/cleanup.ts`.

## DP-25 Retired release pointers are still read `observed`
- Given the app refreshes the catalog
- When it looks for `current-release.json`, `business-catalog.json` or `current-landing.json`
- Then nothing on main writes them and the app reports a legacy catalog; this is leftover code, not wanted behaviour

Evidence: `services/lakehouse/releaseCatalog.ts`, `landingCatalog.ts`, `store/slices/lakehouseSlice.ts`.

## DP-26 Accessibility is gated `observed`
- Given a portal change
- When check-portal runs
- Then axe findings beyond `a11y/a11y-baseline.json` fail it

Evidence: `dev.yml`, `portal/app/a11y`.

## Code paths and coverage
| Path | Requirements |
|---|---|
| `portal/worker/src/index.js`, `portal/app/functions/api` | DP-01, DP-02, DP-03, DP-06, DP-07, DP-08 |
| `portal/publish_index.py`, `portal/portal.yaml`, `portal/__init__.py` | DP-09, DP-10 |
| `portal/cloudflare_setup.py`, `.github/workflows/deploy-portal.yml` | DP-01, DP-11 |
| `portal/app/src/pages`, `portal/app/src/main.tsx`, `portal/app/src/hooks`, `portal/app/src/types`, `portal/app/src/vite-env.d.ts`, `portal/app/src/index.css`, `portal/app/src/components/{layout,command-palette}`, `portal/app/src/components/workspace/{WorkspaceTabs,SortableTab}.tsx`, `portal/app/src/store/slices/tabSlice.ts` | DP-12, DP-22 |
| `portal/app/src/components/{editor,table}`, `portal/app/src/components/workspace/{SqlTab,ExplainPlanViewer,HomeTab}.tsx` | DP-04, DP-13, DP-14 |
| `portal/app/src/components/saved-queries`, `portal/app/src/components/workspace/QueryHistory.tsx`, `portal/app/src/services/persistence`, `portal/app/src/store/index.ts`, `portal/app/src/store/types.ts`, `portal/app/src/store/slices/{querySlice,profileSlice}.ts` | DP-15, DP-24 |
| `portal/app/src/services/{duckdb,engine}`, `portal/app/src/store/slices/{duckdbSlice,schemaSlice}.ts` | DP-04, DP-13 |
| `portal/app/src/services/lakehouse`, `portal/app/src/store/slices/lakehouseSlice.ts` | DP-16, DP-17, DP-18, DP-25 |
| `portal/app/src/components/{explorer,folders}`, `portal/app/src/components/workspace/{R2ExplorerTab,R2LakehouseBrowser,R2ExplorerLauncher}.tsx`, `portal/app/src/store/slices/fileSystemSlice.ts` | DP-17, DP-19, DP-20 |
| `portal/app/src/components/catalog` | DP-18 |
| `portal/app/src/components/workspace/SettingsTab.tsx`, `portal/app/src/components/theme` | DP-21 |
| `portal/app/src/components/workspace/ReviewDecisionsTab.tsx` | DP-23 |
| `portal/app/src/lib` | DP-13, DP-19, DP-20, DP-23 (helpers) |
| `portal/app/a11y` | DP-26 |
| `portal/app/public` | DP-12 (images), DP-24 (`sw.js`) |
| `portal/app/src/components/{ui,common}` | none needed (building blocks, no own behaviour) |
| `portal/app/*` | DP-11 (build, lint and package settings; licence and notes of Duck-UI) |
