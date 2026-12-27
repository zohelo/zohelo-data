"""What was started already, asked from GitHub.

Moved here from ingestion/common/scheduler.py by OPER-022.
Holds, unchanged: READ_RETRY_PAUSES, READ_RETRY_STATUSES, DEFAULT_WINDOW, MAX_WINDOW, DISPATCH_RUN, SCHEDULER_PAGES,
_minute, _read, window, _windows, pipeline_runs.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import os
import time

import requests

# GitHub's API answers a read with a 5xx now and then (scheduler run 47687394645: 502 Bad Gateway on one page of
# the catch-up history, so the run failed and opened alert #3565). A read is repeated after these pauses; a write
# (a dispatch) is never repeated, because a lost answer may hide a started run.
READ_RETRY_PAUSES = (5, 20)

READ_RETRY_STATUSES = {429, 500, 502, 503, 504}

DEFAULT_WINDOW, MAX_WINDOW = 60, 360

DISPATCH_RUN = "scheduler: dispatch due runs"  # Pipeline run that starts the scheduler by dispatch (#802)

SCHEDULER_PAGES = 10  # pages of 100 dispatched runs searched for the previous scheduler run


def _minute(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(second=0, microsecond=0)


def _read(url: str, token: str, params: dict, pauses=READ_RETRY_PAUSES, sleep=time.sleep) -> requests.Response:
    """GET from the GitHub API, repeated after a connection error or a 429/5xx answer; the last error is raised."""
    for pause in (*pauses, None):
        try:
            response = requests.get(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                params=params,
                timeout=30,
            )
            if response.status_code not in READ_RETRY_STATUSES or pause is None:
                response.raise_for_status()
                return response
        except (requests.ConnectionError, requests.Timeout):
            if pause is None:
                raise
        sleep(pause)
    raise AssertionError("unreachable")


def window(repo: str | None, token: str | None, now: datetime) -> tuple[datetime, int, int | None, datetime | None]:
    """(end minute, window minutes, raw gap, start minute) for this scheduler run.

    Scheduler runs are schedule events and dispatches of DISPATCH_RUN (their run name ends
    with it), so the two triggers share one window and never repeat a minute. Both ends
    are the runs' queue times (created_at): the window is (previous run's minute, this
    run's minute], so consecutive runs cover each minute once and a skipped
    or late run is caught up by the next one. Runs are ordered by queue time, then id; when the
    previous run was queued in the same minute the window is empty. A failed previous run
    still counts as covering its minutes; a cancelled one (replaced while queued) does not;
    scheduler dispatches count only on main. Unknown history: the last 60 minutes up to now.

    When the raw gap between two scheduler runs exceeds MAX_WINDOW minutes, only the last
    MAX_WINDOW minutes are returned as the window; the caller is responsible for walking the
    rest of the gap in MAX_WINDOW chunks so weekly/monthly cron slots are never skipped
    (#839)."""
    fallback = (now.replace(second=0, microsecond=0), DEFAULT_WINDOW, None, None)
    if not repo or not token:
        return fallback
    try:
        current_id = os.environ.get("GITHUB_RUN_ID", "")
        key = lambda r: (datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")), int(r["id"]))  # noqa: E731
        url = f"https://api.github.com/repos/{repo}/actions/workflows/pipeline.yml/runs"
        runs, current, complete = [], [], False
        # The scheduler's own source dispatches (hundreds a day) share the workflow_dispatch list, so the previous
        # scheduler run is searched page by page until one is found: a single page missed it, and every run then
        # re-dispatched all slots since the last GitHub schedule event (22 Dec 2026, 11 days of runs each half hour).
        for event, pages in (("schedule", 1), ("workflow_dispatch", SCHEDULER_PAGES)):
            for page in range(1, pages + 1):
                params = {"event": event, "per_page": 100, "page": page}
                listed = _read(url, token, params).json()["workflow_runs"]
                found = [
                    r
                    for r in listed
                    if event == "schedule"
                    or (r.get("head_branch") == "main" and str(r.get("display_title", "")).endswith(DISPATCH_RUN))
                ]
                current += [r for r in found if str(r["id"]) == current_id]
                # A run cancelled while queued (a newer one replaced it in the concurrency group) never ran.
                found = [r for r in found if r.get("conclusion") != "cancelled"]
                runs += found
                if event == "workflow_dispatch" and current:
                    complete = len(listed) < 100 or any(key(r) < key(current[0]) for r in found)
                    if complete:
                        break
        if not current:
            return fallback
        earlier = [r for r in runs if key(r) < key(current[0])]
        # Older dispatches left unread: an earlier schedule event alone may be far older than the real previous run.
        searched = complete or current[0].get("event") == "schedule"
        if not earlier or not searched:
            return fallback
        end = _minute(current[0]["created_at"])
        start = _minute(max(earlier, key=key)["created_at"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return fallback
    gap = int((end - start).total_seconds() // 60)
    # gap 0: the previous scheduler run was queued in this same minute and already covered it.
    return end, max(0, min(MAX_WINDOW, gap)), gap, start


def _windows(end: datetime, start: datetime | None, minutes: int, gap: int | None) -> list[tuple[datetime, int]]:
    """(end minute, minutes) chunks covering (start, end] in MAX_WINDOW steps.

    A single chunk when gap <= MAX_WINDOW; otherwise walk back from ``end`` in
    MAX_WINDOW chunks so a cron slot anywhere in the gap is checked (#839)."""
    if start is None or gap is None or gap <= MAX_WINDOW:
        return [(end, minutes)]
    chunks: list[tuple[datetime, int]] = []
    chunk_end = end
    while chunk_end > start:
        chunk_start = max(start, chunk_end - timedelta(minutes=MAX_WINDOW))
        chunks.append((chunk_end, int((chunk_end - chunk_start).total_seconds() // 60)))
        chunk_end = chunk_start
    return chunks


def pipeline_runs(repo: str, token: str, since: datetime, until: datetime) -> dict[str, list[dict]]:
    """Dispatched Pipeline runs created from ``since``'s day to ``until``'s day, by run name.

    Read one day at a time: the runs API returns at most 1,000 results per query, and the
    scheduler's own dispatches add ~48 runs a day, so one query over weeks would drop the
    oldest runs (#855 review). A day that fills every page raises (history incomplete)."""
    out: dict[str, list[dict]] = {}
    url = f"https://api.github.com/repos/{repo}/actions/workflows/pipeline.yml/runs"

    def read(created: str) -> list[dict] | None:
        """Every run of ``created``; None when the answer is cut at 1,000 results."""
        found: list[dict] = []
        for page in range(1, 11):
            params = {"event": "workflow_dispatch", "created": created, "per_page": 100, "page": page}
            runs = _read(url, token, params).json()["workflow_runs"]
            found += runs
            if len(runs) < 100:
                return found
        return None

    day = since.date()
    while day <= until.date():
        runs = read(day.isoformat())
        if runs is None:  # a day with over 1,000 runs is read hour by hour
            runs = []
            for hour in range(24):
                part = read(f"{day}T{hour:02d}:00:00Z..{day}T{hour:02d}:59:59Z")
                if part is None:
                    raise ValueError(f"run history incomplete for {day} {hour:02d}h: over 1,000 runs")
                runs += part
        for r in runs:
            out.setdefault(str(r.get("display_title", "")), []).append(r)
        day += timedelta(days=1)
    return out
