#!/usr/bin/env python3
"""Alerts of failed Pipeline runs: one open alert per cause, made through ops/alerts/ (OPS-07).

Run by the Pipeline workflow's `notify` job when any job of the run failed or was cancelled, and by the scheduler after
its run with `--states`. A failure of a source is not posted here: ops/alerts/states.py makes its alert from
_control/health.json, which `--states` makes equal to the open alerts. A run of the scheduler or of the platform
(ops.yml, codeql and others) has the cause "platform:scheduler" or "platform:<run name>"; its alert is opened once and
closed by the next good run: `--states` with JOB_STATUS "success" closes the alert of the scheduler.
Needs GITHUB_TOKEN with `issues: write`; reads the run context from the environment.

``--check-jobs`` (runs with an extract step): the extract jobs continue on error so landed files
still reach Bronze, which hides their failure from the workflow's failure(); the run's job
conclusions are read (`actions: read`) and an alert is raised only when a job failed or was
cancelled (a publish replaced in its queue by a newer one is cancelled by design and does not count;
a cancelled model build does count, #2950: since silver_gold.queue no build is replaced, and the runs it
covered have already ended green). When
every failed job is such an extract leg, this job then exits 1, so the run concludes "failure" for
the scheduler's catch-up and the tracker; when any other job failed, the run fails anyway and this
job ends green once the alert is posted (#2575), so a red notify always means the alert itself failed.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import os
from pathlib import Path
import sys
import time

import requests

from ops.alerts import states
from ops.alerts.cause import close_alert, raise_alert
from ops.runs.health import read

API = "https://api.github.com"
CANCELLED_BY_DESIGN = ("gold.publish",)  # a newer queued publish replaces an older queued one
CONTINUE_ON_ERROR = "landing.extract"  # pipeline.yml: the extract legs continue on error
# Every job this one needs has ended before it starts, but the jobs API can still report one as in_progress for a
# few seconds (run 46938397572: landing.extract ended 18:21:09, notify read it as in_progress at 18:21:13 and
# raised a false alert, #3211). An unfinished job is read again after these pauses before it counts as failed.
UNFINISHED_PAUSES = (10, 20, 30)
UNFINISHED = " (status "  # failed_jobs marks a job not yet completed as "<name> (status <status>)"
REPOSITORY = Path(__file__).resolve().parent.parent  # the register is read from ingestion/register/ under it
SOURCES = REPOSITORY / "ingestion" / "sources"  # a run of one of these sources is told by the states
PLATFORM = "platform"
DISPATCH = "scheduler: dispatch due runs"  # the run name of the scheduler when a dispatch starts it
SCHEDULER = "platform:scheduler"


def failed_jobs(session: requests.Session, repo: str, run_id: str) -> list[str]:
    """Names of the run's jobs that ended failed or cancelled (this notify job excluded)."""
    names, page = [], 1
    while True:
        response = session.get(
            f"{API}/repos/{repo}/actions/runs/{run_id}/jobs", params={"per_page": 100, "page": page}, timeout=30
        )
        response.raise_for_status()
        jobs = response.json().get("jobs") or []
        for job in jobs:
            name, conclusion = job.get("name") or "", job.get("conclusion")
            if name == "notify":
                continue
            if conclusion is None and job.get("status") != "completed":  # not finished: never fail open
                names.append(f"{name}{UNFINISHED}{job.get('status')})")
                continue
            if conclusion == "failure" or (conclusion == "cancelled" and not name.startswith(CANCELLED_BY_DESIGN)):
                names.append(name)
        if len(jobs) < 100:
            return names
        page += 1


def failed_jobs_settled(
    session: requests.Session, repo: str, run_id: str, pauses=UNFINISHED_PAUSES, sleep=time.sleep
) -> list[str]:
    """failed_jobs, read again while a job is still reported unfinished; one still unfinished after the
    pauses counts as failed (never fail open)."""
    failed = failed_jobs(session, repo, run_id)
    for pause in pauses:
        if not any(UNFINISHED in name for name in failed):
            break
        print(f"job status not settled, reading again in {pause} s: {failed}")
        sleep(pause)
        failed = failed_jobs(session, repo, run_id)
    return failed


def cause_of(run_source: str, run: str) -> str:
    """The cause of the alert of this run: the scheduler's or the platform's; "" when the states tell it instead."""
    if not run_source or run == DISPATCH:
        return SCHEDULER
    if run_source == PLATFORM or (SOURCES / f"{run_source}.yaml").is_file():
        return ""
    return f"platform:{run}"


def hidden_failure(failed: list[str]) -> bool:
    """True when the run would end "success" despite the failures: every failed job is an extract leg,
    which continues on error. The scheduler's catch-up would then treat the slot as done, so this job
    fails to give the run its true conclusion; any other failed job already fails the run."""
    return bool(failed) and all(name.startswith(CONTINUE_ON_ERROR) for name in failed)


def _session(token: str) -> requests.Session:
    """A session that asks GitHub with the token of this run."""
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    return session


def _raise_platform(cause: str, link: str) -> None:
    """Opens the alert of a run of the scheduler or the platform, or adds the day to the open one."""
    what = f"{cause.removeprefix('platform:')} failed"
    affected = "the next runs of the platform may miss their data"
    raise_alert(cause, what, datetime.now(UTC).date().isoformat(), affected, f"read the failed jobs in {link}")


def _states() -> int:
    """Makes the open alerts equal to the states of the sources; after a good scheduler run its alert closes."""
    states.sync(read())
    if os.environ.get("JOB_STATUS") == "success":
        close_alert(SCHEDULER, os.environ.get("GITHUB_RUN_ID", ""))
    return 0


def main(argv=None) -> int:
    """Reads the options; with --states makes the alerts of the states, else raises the alert of this run."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-jobs", action="store_true", help="alert only if a job of the run failed")
    parser.add_argument("--states", action="store_true", help="make the alerts equal to _control/health.json")
    args = parser.parse_args(argv)
    if args.states:
        return _states()
    repo, token, run_id = (os.environ.get(k, "") for k in ("GITHUB_REPOSITORY", "GITHUB_TOKEN", "GITHUB_RUN_ID"))
    if not (repo and token and run_id):
        print("missing GITHUB_REPOSITORY, GITHUB_TOKEN or GITHUB_RUN_ID", file=sys.stderr)
        return 1
    run_source = os.environ.get("RUN_SOURCE", "")
    run = os.environ.get("RUN_NAME") or "schedule"
    failed: list[str] = []
    if args.check_jobs:
        failed = failed_jobs_settled(_session(token), repo, run_id)
        if not failed:
            print("no failed or cancelled job: no alert")
            return 0
        print(f"failed or cancelled: {failed}")
    cause = cause_of(run_source, run)
    if cause:
        _raise_platform(cause, f"https://github.com/{repo}/actions/runs/{run_id}")
    return 1 if hidden_failure(failed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
