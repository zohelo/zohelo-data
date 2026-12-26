# Running the platform: behaviour specification

Module: how runs are scheduled, executed, watched, paid for and cleaned up. Scope: `run.py`, `.github/workflows/`
(except `deploy-portal.yml`, see data-portal), `.github/actions/`, `ops/`, `ingestion/common/{scheduler,report,r2,s3_retry,catalog_budget,robots}.py`
as far as they are run behaviour, `warehouse/{build,build_queue,changed,catalog,dbt_http_log}.py`.
Audit state: origin/main on 23 Dec 2026. Tags: observed (seen in code or run history) or inferred. Nothing here is newly confirmed.

## OP-01 Declared schedules `observed`
- Given a source (or `platform`) with a `schedule` list of cron, run and filter in its declaration
- When the slot's time has come
- Then the scheduler dispatches that Pipeline run, and at most one run a week past Landing is declared per source

Evidence: `ingestion/common/scheduler.py` (`weekly_problems`, O46), `run.py schedule --check`, `warehouse/warehouse.yaml`.

## OP-02 Missed runs are caught up `observed`
- Given a periodic slot with no successful or still-running run since it was due
- When the scheduler next runs, within 32 days of the slot
- Then it starts the run again, at most twice per slot; a cancelled run counts as one of the two

Evidence: `scheduler.py` `catch_up` (CATCH_UP_ATTEMPTS=2, CATCH_UP_DAYS=32), docs/operating.md, #839.

## OP-03 One model build at a time, none lost `observed`
- Given several runs that need a shared build
- When they queue
- Then one builds, one waits, and a run whose work the waiting build covers does not queue another

Evidence: `warehouse/build_queue.py`, `pipeline.yml` concurrency group `zohelo-pipeline-build`, #2932.

## OP-04 Failures reach the owner `observed`
- Given a failed or cancelled Pipeline run
- When it ends
- Then an alert issue "Pipeline failed: <source> · <run>" is opened, commented, or reopened if closed less than 14 days ago, and linked to its source epic

Evidence: `pipeline.yml` job `notify`, `ops/notify_failure.py`. A run the owner cancels by hand also raises an alert (runs of 22 Dec 2026).

## OP-05 Anything destructive is opt-in `observed` (rule) `inferred` (coverage)
- Given an upkeep script that changes or deletes
- When it runs without `--apply` or `--delete`
- Then it only reports

Evidence: `ops/README.md`, script docstrings.

## OP-06 Catalog spending has a limit `observed`
- Given a billing cycle starting on the 16th
- When the cycle's R2 Data Catalog operations reach 900,000
- Then guarded activities refuse to start (run.py exit 3); only the loading activities listed in D58 may continue

Evidence: `ingestion/common/catalog_budget.yaml` and `.py`, #3696, #3760. Only an owner override (`catalog_budget_override`) passes.

## OP-07 The external clock starts the scheduler `observed`
- Given GitHub drops many scheduled triggers
- When the Cloudflare Worker `zohelo-scheduler` fires (minutes 17 and 47)
- Then it dispatches the Pipeline run "scheduler: dispatch due runs" as the organisation's GitHub App

Evidence: `ops/scheduler_worker/`, `ops/scheduler_trigger.py`, #802.

## OP-08 A missing clock is noticed `observed`
- Given the Worker should dispatch 48 times a day
- When the daily heartbeat (05:06 UTC in ops.yml) counts fewer than 40 dispatches in 24 hours
- Then the Ops run fails and raises an alert

Evidence: `scheduler_trigger.py` `heartbeat_count`, `ops.yml`. Defect: it counts only the first 1000 runs of any kind, so a busy day gives a false alert (#3883).

## OP-09 The scheduler covers the time since it last ran `observed`
- Given a gap since the previous scheduler run
- When the scheduler runs
- Then it looks at every slot in the gap in chunks of at most 360 and reads run history by day, then by hour when a day passes 1000 runs; if history is incomplete it stops and fails

Evidence: `scheduler.py` `pipeline_runs`, #3810, #3814.

## OP-10 Release-aware triggers `observed`
- Given a schedule entry tied to `warehouse/seeds/release_calendar.csv` with `after_minutes` 0 to 1440
- When a listed release time plus that delay has passed
- Then the run is due

Evidence: `scheduler.py`. Only NBP releases are in the calendar today (55 rows).

## OP-11 Dispatch problems fail the scheduler run `observed`
- Given a due run that cannot be dispatched or has an invalid declaration
- When the scheduler ends
- Then it exits 1; a dispatch is never retried inside the same run

Evidence: `scheduler.py` `main`, `_dispatch`.

## OP-12 A run is a fixed chain of activities `observed`
- Given a chosen run name
- When `run.py plan` is called
- Then the workflow runs Landing inspect, extract, verify, Bronze load, verify, archive, prune, model build, Gold facts and publish, portal index, in that order, only the activities the source implements and authorizes

Evidence: `run.py`, `pipeline.yml`. Every job has a time limit.

## OP-13 One failed extract leg does not stop the others `observed`
- Given parallel Landing extract jobs
- When one fails
- Then the others finish and later steps run; the run still raises an alert

Evidence: `pipeline.yml` `continue-on-error`, `notify_failure.py --check-jobs`.

## OP-14 A load that runs out of time continues `observed`
- Given a Bronze load that stops on its time budget with work left (exit 2)
- When the activity action allows continuation
- Then the job ends green with a warning and a continuation job finishes the work

Evidence: `.github/actions/activity/action.yml`, `pipeline.yml`, D49.

## OP-15 Runs of one source do not overlap `observed`
- Given two runs of one source
- When both write
- Then the concurrency group per source makes one wait; read-only runs use a separate group

Evidence: `pipeline.yml` concurrency.

## OP-16 Scheduled builds rebuild only what changed `observed`
- Given a build with no filter
- When it starts
- Then only models whose inputs, SQL or config changed since their last build are built; `fqn:*` builds all

Evidence: `warehouse/changed.py`, `build.py`, policy #822.

## OP-17 Throttled or conflicting commits are retried `observed`
- Given a build node that fails with HTTP 429 or "Failed to commit Iceberg transaction"
- When the build has attempts left
- Then only those nodes are retried after 60, 180 and 420 seconds; other errors are not retried

Evidence: `build.py`, 92d711f7 (#3876). Seed uploads that hit 429 are covered by that change but no platform build has run since to show it.

## OP-18 Object storage calls survive throttling `observed`
- Given a 429 or 5xx answer from R2
- When pyiceberg or the S3 client reads or writes
- Then it retries with backoff

Evidence: `ingestion/common/s3_retry.py`, `r2.py`.

## OP-19 Each activity is capped and counted `observed`
- Given any activity
- When it uses the catalog
- Then its operations are counted (pyiceberg and DuckDB HTTP log), stopped at its ceiling times 1.2, added to `_control/platform/catalog_operations.json`, and at most one full shared build (150 or more models) runs per day

Evidence: `catalog_budget.py`, `dbt_http_log.py`.

## OP-20 Landing receipts are read once per process `observed`
- Given a receipt already read by this process
- When it is needed again
- Then it is served from memory

Evidence: `ingestion/common/r2.py` `read_receipt`. A new process (each job) reads it again.

## OP-21 Run results are readable without logs `observed`
- Given any activity
- When it ends
- Then its result is an annotation and a step summary, capped near 4 KB

Evidence: `ingestion/common/report.py`.

## OP-22 A killed runner leaves a trace `observed`
- Given an activity that fails or is cancelled
- When it ends
- Then free disk and memory over the last minutes and out-of-memory lines are annotated; live notices are written while it runs

Evidence: `ops/runner_resources.py`, activity action.

## OP-23 A new model catalog is published by main only `observed`
- Given a finished build
- When it ran on main in the Pipeline
- Then `_portal_catalog/v1/catalog.json` is written from dbt's artifacts; other runs skip the write

Evidence: `warehouse/catalog.py`, #2106.

## OP-24 Upkeep runs on a weekly and daily timetable `observed`
- Given ops.yml's cron table
- When a slot fires
- Then: daily 05:00 backlog sync (no creation), daily 05:06 heartbeat, Monday snapshot expiry, orphan removal (older than 48 h), security alert mirroring, tracker and release notes, Sunday CodeQL; a failed scheduled task raises an alert

Evidence: `ops.yml` jobs `resolve`, `upkeep-alert`, `codeql-alert`, `release-notes`, `branch-cleanup`.

## OP-25 Snapshot and orphan cleanup `observed`
- Given tables with old snapshots
- When `expire_snapshots --apply` and then `orphan_files --delete` run
- Then only the current snapshot is kept and unreferenced Parquet older than the minimum age is removed, never more than half of the files (`--max-share 0.5`); catalog auto maintenance stays off (D57)

Evidence: `ops/expire_snapshots.py`, `orphan_files.py`, `catalog_maintenance.py`.

## OP-26 Data repair tools need exact approval `observed`
- Given a repair that removes or restores data
- When it runs with `--apply`
- Then it acts only on the stated candidates; `bronze_dedupe` and `retire_tables` refuse when counts differ from the approved ones; `restore_from_archive` never overwrites and checks SHA-256

Evidence: `ops/{bronze_dedupe,retire_tables,restore_from_archive,retry_rejected,latest_only,retired_landing}.py`.

## OP-27 Read-only inspection tools `observed`
- Given a need to see what is stored
- When one of these runs
- Then it writes nothing to data: `platform_inventory`, `landing_objects`, `gold_keys`, `source_status`, `tracker` (the tracker does update its pinned issue)

Evidence: module docstrings.

## OP-28 Credentials are proven by use `observed`
- Given the variables and secrets the repository uses
- When `check_credentials` runs
- Then each is shown to reach the job and work, read-only keys must fail to write, and values are not printed

Evidence: `ops/check_credentials.py`.

## OP-29 Security alerts become Bugs `observed`
- Given an open Dependabot or code-scanning alert in one of the three repositories
- When `security_alerts apply` runs
- Then one Bug exists per alert and is closed when the alert is no longer open; at most 200 writes

Evidence: `ops/security_alerts.py`, #1974. CodeQL runs from `ops.yml`; `dependabot.yml` proposes weekly updates without major versions.

## OP-30 Weekly release note `observed`
- Given pull requests merged since the last `engine-*` release
- When `release_notes` runs
- Then a release `engine-<year>-W<week>` lists them; with none, nothing is created

Evidence: `ops/release_notes.py`, #1977.

## OP-31 Leftover branches are removed `observed`
- Given a merged pull request from the same repository, or a `test/*` or `dev/*` branch with no open pull request older than the minimum age
- When branch cleanup runs
- Then it deletes the branch; `main` and branches with open pull requests are never touched

Evidence: `branch-cleanup.yml`, `ops/branch_cleanup.py`.

## OP-32 Backlog issues mirror the plan files `observed`
- Given `.github/backlog/` YAML
- When `backlog_sync` validates, plans or applies
- Then issues match the plan (at most 400 writes), and a pull request passes `pr-check` only if it closes an open Task or Bug

Evidence: `ops/backlog_sync.py`, `docs/backlog.md`. `ops/project.py` reads and updates the organisation project board.

## OP-33 Pull requests are checked before merge `observed`
- Given a pull request labelled `merge:check`
- When the `check` job runs
- Then PR link check, [auto] quality rules, offline dbt compile, dbt parse and secret scan must pass; portal changes also run lint, type check, build and accessibility

Evidence: `dev.yml`, `ops/repo_check.py`, `ops/dbt_compile.py`, `docs/quality.md`. Only `check` is required by the branch rules (#1566).

## OP-34 Branch trials run behind the budget `observed`
- Given a dispatch of Dev on a branch other than main with a script name
- When it runs `dev/<script>.py`
- Then it runs under the catalog budget; `dev/` never lives on main

Evidence: `dev.yml` job `dev`.

## OP-35 Measure names are translated on demand `observed`
- Given a manual dispatch of Batch labels
- When step is submit, then collect
- Then names go to the model API without a stored key, and the results arrive as a pull request to seed files

Evidence: `batch-labels.yml`, `ops/measure_names.py`, O47.

## OP-36 Fetching honours robots rules `observed`
- Given a source that reads web pages
- When Landing runs
- Then robots.txt is read first and a closed path or an unreadable file stops the fetch

Evidence: `ingestion/common/robots.py`, `run.py`. Defect: the robots request ignores a source's own certificate bundle (#3791).

## Code paths and coverage
| Path | Requirements |
|---|---|
| `run.py` | OP-01, OP-06, OP-12, OP-36 |
| `.github/workflows/pipeline.yml`: scheduler | OP-02, OP-09, OP-11 |
| `.github/workflows/pipeline.yml`: plan, landing-inspect, landing-extract, verify | OP-12, OP-13 |
| `.github/workflows/pipeline.yml`: bronze-load, continuation, bronze-verify, landing-archive, archive-prune | OP-12, OP-14 |
| `.github/workflows/pipeline.yml`: build-queue, silver-gold-build | OP-03, OP-16, OP-17 |
| `.github/workflows/pipeline.yml`: gold-facts, gold-publish, serving-refresh-index, gold-observations | OP-12, OP-15 (table rules: gold and data-portal specs) |
| `.github/workflows/pipeline.yml`: notify | OP-04 |
| `.github/workflows/ops.yml` | OP-08, OP-24, OP-29 |
| `.github/workflows/dev.yml` | OP-33, OP-34 |
| `.github/workflows/branch-cleanup.yml` | OP-31 |
| `.github/workflows/batch-labels.yml` | OP-35 |
| `.github/actions/activity` | OP-14, OP-22 |
| `.github/dependabot.yml` | OP-29 |
| `ops/{scheduler_trigger.py,scheduler_worker}` | OP-07, OP-08 |
| `ops/{notify_failure.py,runner_resources.py}` | OP-04, OP-22 |
| `ops/{expire_snapshots.py,orphan_files.py,catalog_maintenance.py}` | OP-25 |
| `ops/{bronze_dedupe.py,retire_tables.py,restore_from_archive.py,retry_rejected.py,latest_only.py,retired_landing.py}` | OP-05, OP-26 |
| `ops/{platform_inventory.py,landing_objects.py,gold_keys.py,source_status.py,tracker.py}` | OP-27 |
| `ops/check_credentials.py` | OP-28 |
| `ops/{security_alerts.py,release_notes.py,branch_cleanup.py}` | OP-29, OP-30, OP-31 |
| `ops/{backlog_sync.py,project.py}` | OP-32 |
| `ops/{repo_check.py,dbt_compile.py}` | OP-33 |
| `ops/measure_names.py` | OP-35 |
| `ingestion/common/scheduler.py` | OP-01, OP-02, OP-09, OP-10, OP-11 |
| `ingestion/common/{catalog_budget.py}`, `warehouse/dbt_http_log.py` | OP-06, OP-19 |
| `ingestion/common/{r2.py,s3_retry.py,report.py,robots.py}` | OP-18, OP-20, OP-21, OP-36 |
| `warehouse/{build.py,build_queue.py,changed.py,catalog.py}` | OP-03, OP-16, OP-17, OP-23 |

Not covered here: `ops/gold_shape.yaml` (data read by gold checks, gold spec).
| `ops/{README.md,__init__.py,measure_names.requirements.txt}`, `ingestion/__init__.py`, `ingestion/common/__init__.py`, `warehouse/{__init__.py,.gitignore}` | none needed (notes, package files) |
| `.gitleaks.toml` | OP-33 |
| `requirements.in`, `requirements.txt`, `pyproject.toml`, `.python-version`, `.node-version` | OP-12 (versions every run installs) |
