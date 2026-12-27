"""Audit run records, remove old ones and report runs without records."""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta
import json
import os
import re
from typing import Any
import urllib.error
import urllib.request

import botocore.exceptions

from ingestion.common.r2 import s3

YEARS_TO_KEEP = 2
CONTROL_RUNS_PREFIX = "_control/runs/"


def _parse_today(today: str) -> str:
    """Return today as YYYY-MM-DD."""
    if isinstance(today, str) and len(today) == 10:
        return today
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _get_cutoff_date(today_str: str) -> str:
    """Return the cutoff date two years before today."""
    try:
        d = datetime.strptime(today_str, "%Y-%m-%d").date()
        try:
            return d.replace(year=d.year - YEARS_TO_KEEP).isoformat()
        except ValueError:
            return d.replace(year=d.year - YEARS_TO_KEEP, day=28).isoformat()
    except (ValueError, TypeError):
        return "2024-01-01"


def _list_record_files() -> list[str]:
    """Return all record file paths under control runs."""
    client = s3()
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    prefix = CONTROL_RUNS_PREFIX
    try:
        paginator = client.get_paginator("list_objects_v2")
        keys: list[str] = []
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for content in page.get("Contents", []):
                key = str(content.get("Key", ""))
                if re.match(r"^_control/runs/\d{4}-\d{2}-\d{2}/[^/]+\.json$", key):
                    keys.append(key)
        return keys
    except (botocore.exceptions.ClientError, OSError, ValueError):
        return []


def _process_cleanup(today_str: str) -> tuple[int, int, list[str], bool]:
    """Clean up run records older than 2 years and return stats."""
    cutoff = _get_cutoff_date(today_str)
    files = _list_record_files()
    total = len(files)
    if total == 0:
        return 0, 0, [], False
    old_files: list[str] = []
    kept_files: list[str] = []
    deleted_days: set[str] = set()
    for f in files:
        parts = f.split("/")
        if len(parts) >= 4 and isinstance(parts[2], str) and parts[2] < cutoff:
            old_files.append(f)
            deleted_days.add(parts[2])
        else:
            kept_files.append(f)
    if len(old_files) > total / 2:
        print("stopped: more than half")
        return 0, total, [], True

    client = s3()
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    for f in old_files:
        with contextlib.suppress(botocore.exceptions.ClientError, OSError, ValueError):
            client.delete_object(Bucket=bucket, Key=f)

    days_str = ", ".join(sorted(deleted_days))
    print(f"deleted: {len(old_files)} ({days_str}), kept: {len(kept_files)}")
    return len(old_files), len(kept_files), sorted(deleted_days), False


def _fetch_github_runs() -> list[dict[str, Any]]:
    """Fetch pipeline runs from GitHub API."""
    repo = os.environ.get("GITHUB_REPOSITORY", "zohelo/zohelo-data")
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    token = os.environ.get("GITHUB_TOKEN", "")
    url = f"{api_url}/repos/{repo}/actions/workflows/pipeline.yml/runs"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list):
                return [r for r in data if isinstance(r, dict)]
            if isinstance(data, dict):
                runs = data.get("workflow_runs", [])
                if isinstance(runs, list):
                    return [r for r in runs if isinstance(r, dict)]
            return []
    except (urllib.error.URLError, json.JSONDecodeError, OSError, ValueError, AttributeError):
        return []


def _filter_runs(runs: list[dict[str, Any]], today_str: str, oldest_record: str) -> list[dict[str, Any]]:
    """Filter runs that need auditing."""
    try:
        d = datetime.strptime(today_str, "%Y-%m-%d").date()
        d1 = (d - timedelta(days=1)).isoformat()
        d2 = (d - timedelta(days=2)).isoformat()
        target_days = {d1, d2}
    except (ValueError, TypeError):
        return []

    valid: list[dict[str, Any]] = []
    for r in runs:
        created_at = r.get("created_at")
        if not isinstance(created_at, str) or len(created_at) < 10:
            continue
        run_day = created_at[:10]
        if run_day not in target_days or (oldest_record and run_day < oldest_record):
            continue
        status = r.get("status")
        if status in ("in_progress", "queued"):
            continue
        conclusion = r.get("conclusion")
        if conclusion in ("cancelled", "skipped"):
            continue
        title = r.get("display_title", "")
        name = r.get("name", "")
        if "scheduler: dispatch due runs" in str(title) or "scheduler: dispatch due runs" in str(name):
            continue
        valid.append(r)
    return valid


def _get_oldest_record_day(files: list[str]) -> str:
    """Return the oldest day string among record files."""
    days: set[str] = set()
    for f in files:
        parts = f.split("/")
        if len(parts) >= 4:
            days.add(parts[2])
    return min(days) if days else ""


def _check_missing_runs(runs: list[dict[str, Any]], record_files: list[str]) -> list[dict[str, Any]]:
    """Return runs that lack a record file."""
    record_runs: set[str] = set()
    for f in record_files:
        parts = f.split("/")
        if len(parts) >= 4:
            filename = parts[3]
            run_part = filename.split("-")[0]
            if run_part:
                record_runs.add(run_part)

    missing: list[dict[str, Any]] = []
    for r in runs:
        run_id = r.get("id")
        if run_id is None:
            continue
        if str(run_id) not in record_runs:
            missing.append(r)
    return missing


def _report_missing(missing: list[dict[str, Any]]) -> None:
    """Report missing runs and update alerts."""
    try:
        from ops.alerts import cause as alert_cause
    except (ImportError, ValueError):
        alert_cause = None

    if not missing:
        if alert_cause and hasattr(alert_cause, "close_alert"):
            alert_cause.close_alert("runs:no record")
        print("nothing reported")
        return

    numbers = []
    for r in missing:
        rid = r.get("id")
        if rid is not None:
            numbers.append(str(rid))
            url = r.get("html_url")
            if not isinstance(url, str) or not url:
                url = f"https://github.com/zohelo/zohelo-data/actions/runs/{rid}"
            print(f"reported: run {rid} {url}")

    nums_str = ", ".join(numbers)
    print(f"reported: run {nums_str}")

    if alert_cause and hasattr(alert_cause, "raise_alert"):
        alert_cause.raise_alert(
            "runs:no record",
            "missing runs",
            "",
            nums_str,
            "check runs",
        )


def main(today: str = "") -> int:
    """Audit run records and report missing ones."""
    today_str = _parse_today(today)
    _, _, _, stopped = _process_cleanup(today_str)
    if stopped:
        return 1

    record_files = _list_record_files()
    oldest_record = _get_oldest_record_day(record_files)
    github_runs = _fetch_github_runs()
    filtered_runs = _filter_runs(github_runs, today_str, oldest_record)
    missing = _check_missing_runs(filtered_runs, record_files)
    _report_missing(missing)
    return 0
