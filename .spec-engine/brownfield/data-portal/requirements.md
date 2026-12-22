# Data portal: baseline requirements (draft)

Module: the signed-in web app at data.zohelo.com. Scope: `portal/`. Usage and setup are in `portal/app/README.md`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Sizes are in `inventory.md`. The portal was not
opened or run for this audit.

## DP-01 Only allowed accounts read data `observed`
- Given a request for data
- When it reaches the API
- Then Cloudflare Access has signed the user in and the API checks the email against the allowed list

Evidence: `portal/worker/src/index.js` `authorize()`, `portal/cloudflare_setup.py`. Enforced by: code. A diagnostic
route `/health` answers before that check with the caller's own email and no data. The live Access settings were
not checked.

## DP-02 Read only `observed`
- Given any request
- When its method is not GET or HEAD
- Then it is refused

Evidence: `index.js`. Enforced by: code.

## DP-03 Downloads by short-lived signed link `observed`
- Given a file a user opens
- When the app asks for it
- Then it gets a signed link that expires

Evidence: `index.js` `issueObjectUrl()`, `verifyObjectUrl()`. Enforced by: code.

## DP-04 Browse files and query them in the browser `observed`
- Given a signed-in user
- When they open the portal
- Then they can browse the stored files and run SQL on them with DuckDB in the browser

Evidence: `portal/app/README.md`, `components/explorer`, `services/duckdb`. Enforced by: nothing.

## DP-05 Features inherited from Duck-UI `observed`
The app is derived from Duck-UI. It also has profiles, saved queries, charts, folders and connections to other
DuckDB servers or browser storage (`components/connection`). Owner, 22 Dec 2026 (`confirmed`): the portal keeps file browsing, SQL and saved queries; profiles, charts and connections are to be removed (#3751).
