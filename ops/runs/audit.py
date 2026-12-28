"""The daily look at the records of the runs (OPER-005): old ones go, a run that left none is reported.

A record is _control/runs/<day>/<run>-<step>.json (ops/runs/record.py). The day is read from the folder, so no record is
opened. One that is older than 2 years is deleted, unless that would be more than half of all: then nothing goes.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
import os
import re
from typing import Any

import requests

from ingestion.common.r2 import s3
from ingestion.common.report import annotate, step_summary
from ops.runs.record import FOLDER

YEARS = 2
DAYS = 2  # so many days before today are compared with the runs at GitHub
RECORD = re.compile(rf"{FOLDER}/(\d{{4}}-\d\d-\d\d)/(\d+)-[^/]+\.json")
RUNS = "https://api.github.com/repos/{repo}/actions/workflows/pipeline.yml/runs"
SCHEDULER = "scheduler: dispatch due runs"
NO_RECORD = "runs:no record"
AT_ONCE = 1000  # keys in one request that deletes


def main(today: str = "") -> int:
    """Deletes the old records and reports the runs without one; 1 when it refused to delete."""
    day = date.fromisoformat(today) if today else datetime.now(UTC).date()
    records = _records()
    old = [key for key in records if records[key][0] < _years_before(day).isoformat()]
    stopped = 2 * len(old) > len(records)
    if stopped:
        _say("error", f"stopped: more than half ({len(old)} of {len(records)} records are older than {YEARS} years)")
    else:
        _delete(old)
        days = sorted({records[key][0] for key in old})
        _say("notice", f"deleted: {len(old)}{f' ({", ".join(days)})' if days else ''}, kept: {len(records) - len(old)}")
    _report(_without_record(day, list(records.values())))
    return int(stopped)


def _years_before(day: date) -> date:
    """The same day two years ago; 28 February for 29 February."""
    last = 28 if (day.month, day.day) == (2, 29) else day.day
    return day.replace(year=day.year - YEARS, day=last)


def _records() -> dict[str, tuple[str, str]]:
    """The key of every record with its day and the number of its run."""
    pages = (
        s3()
        .get_paginator("list_objects_v2")
        .paginate(Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Prefix=f"{FOLDER}/")
    )
    found = (RECORD.fullmatch(item["Key"]) for page in pages for item in page.get("Contents", []))
    return {match[0]: (match[1], match[2]) for match in found if match}


def _delete(keys: list[str]) -> None:
    """Deletes these files; an answer that names one it could not delete ends the step."""
    client = s3()
    for start in range(0, len(keys), AT_ONCE):
        some = [{"Key": key} for key in keys[start : start + AT_ONCE]]
        answer = client.delete_objects(
            Bucket=os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"], Delete={"Objects": some, "Quiet": True}
        )
        if answer.get("Errors"):
            raise RuntimeError(f"{len(answer['Errors'])} records not deleted, the first: {answer['Errors'][0]}")


def _without_record(day: date, records: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The finished runs of the days before today that left no record, the lowest number first."""
    if not records:
        return []
    first, known = min(day for day, _ in records), {run for _, run in records}
    missing = [
        run
        for run in _runs(day)
        if run["conclusion"] not in ("cancelled", "skipped")
        and run["event"] != "schedule"
        and SCHEDULER not in run["display_title"]
        and run["created_at"][:10] >= first
        and str(run["id"]) not in known
    ]
    return sorted(missing, key=lambda run: run["id"])


def _runs(day: date) -> list[dict[str, Any]]:
    """The finished runs of the pipeline that began on the days before this one."""
    found: list[dict[str, Any]] = []
    for back in range(1, DAYS + 1):  # a day at a time: one query gives at most 1,000 runs
        for page in range(1, 11):
            response = requests.get(
                RUNS.format(repo=os.environ.get("GITHUB_REPOSITORY", "zohelo/zohelo-data")),
                params={
                    "created": str(day - timedelta(days=back)),
                    "status": "completed",
                    "per_page": 100,
                    "page": page,
                },
                headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
                timeout=60,
            )
            response.raise_for_status()
            runs = response.json()["workflow_runs"]
            found += runs
            if len(runs) < 100:
                break
    return found


def _report(missing: list[dict[str, Any]]) -> None:
    """Names the runs and opens the one alert, or closes it when nothing is missing."""
    from ops.alerts import cause  # loaded late: the list of all steps loads this file before the alerts are there

    if not missing:
        cause.close_alert(NO_RECORD)
        return
    for run in missing:
        _say("warning", f"reported: run {run['id']} {run['html_url']}")
    cause.raise_alert(
        NO_RECORD,
        "Runs of the pipeline left no record",
        min(run["created_at"][:10] for run in missing),
        f"{len(missing)} runs are missing in the history: {', '.join(run['html_url'] for run in missing)}",
        "open the first of these runs and read why its last step wrote no record",
    )


def _say(level: str, words: str) -> None:
    """The same words in the annotation and in the summary of the job."""
    annotate(level, "run records", words)
    step_summary(words)
