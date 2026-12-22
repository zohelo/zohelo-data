# Running the platform: baseline requirements (draft)

Module: how runs are scheduled, executed, watched and cleaned up. Scope: `run.py`, `.github/workflows/`,
`.github/actions/`, `ops/`, `ingestion/common/{scheduler,report,r2,s3_retry}.py`,
`warehouse/{build,build_queue,changed,catalog}.py`. The procedures are in `docs/operating.md` and `ops/README.md`
and are not repeated here.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`.
No workflow was run for this audit.

State on 22 Dec 2026 (`observed` through the GitHub API): the Pipeline and Ops workflows are disabled by hand, so no
schedule, upkeep task or alert from them runs. The last Pipeline runs shown are from 11 Dec.

## OP-01 Declared schedules `observed`
- Given a source with a `schedule`
- When its time comes
- Then the scheduler starts its run, at most one a week past Landing

Evidence: `docs/operating.md`, `ingestion/common/scheduler.py`. Enforced by: `run.py schedule --check`.

## OP-02 Missed runs are caught up `observed`
- Given a slot with no successful run
- When the scheduler next runs
- Then it starts it again, at most twice per slot

Evidence: `docs/operating.md` (#839), `scheduler.py`. Enforced by: code.

## OP-03 One model build at a time, none lost `observed`
- Given several runs that need a build
- When they are queued
- Then one builds, and a waiting build covers later ones

Evidence: `warehouse/build_queue.py`, `pipeline.yml` concurrency. Enforced by: code.

## OP-04 Failures reach the owner `observed`
- Given a failed or cancelled Pipeline run
- When it ends
- Then an alert issue is opened or updated

Evidence: `pipeline.yml` job `notify`, `ops/notify_failure.py`. Enforced by: workflow. Of 7 scheduled upkeep tasks
only the scheduler heartbeat and the code scan alert (`gaps.md` O4).

## OP-05 Anything destructive is opt-in `observed` (rule) + `inferred` (coverage)
- Given an upkeep script that changes or deletes
- When it runs without `--apply` or `--delete`
- Then it only reports

Evidence: `ops/README.md`. Enforced by: each script; not tested for this audit.

## OP-06 Spending has a limit `inferred`
- Given storage operations that cost money
- When runs would pass the limit of a billing cycle
- Then they stop before passing it

Evidence: issue #3697 and pull request #3696 (open, not merged). **Not met**: no limit is in the code on `main`.
