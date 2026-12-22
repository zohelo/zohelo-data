# Running the platform: gaps against the proposed mandatory elements (generated, no AI)

Element list: `../mandatory-elements.md`.

| # | Element | Checked | Missing |
|---|---|---|---|
| O1 | Every job has a time limit | 30 | 0 |
| O2 | Every workflow states its permissions | 6 | 0 |
| O3 | Every source has a schedule or a stated reason | 148 | 0 |
| O4 | A failed scheduled task raises an alert (upkeep tasks) | 7 | 5 |

## O3. Sources without a schedule (each states its reason)

`opendata_org`, `osm_poland`, `senat`, `uokik_decisions`

## O4. Scheduled tasks that fail without an alert: 5

`orphan_files`, `backlog_sync`, `security_alerts`, `tracker`, `release_notes`
