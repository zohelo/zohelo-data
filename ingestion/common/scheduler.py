"""Declarative schedules: start Pipeline runs that are due.

Schedules are declared, not coded: each ``ingestion/sources/<source>.yaml`` (and
``warehouse/warehouse.yaml`` for source ``platform``) may carry

    schedule:
      - cron: "30 11 * * 1-5"          # UTC, 5 fields: minute hour day month weekday
        run: "full dataflow: landing → bronze → silver → gold → portal"
        filter: ""                      # optional, as in a manual run

The Pipeline workflow's ``schedule`` trigger (twice an hour; GitHub drops many, #802) or a
dispatch of run ``scheduler: dispatch due runs`` runs ``python run.py schedule``, which
dispatches every run whose cron time fell after the previous scheduler run was queued, up
to this run's queue time (GitHub often starts schedules late or skips them, so a fixed
one-hour window would skip or repeat runs; a long gap is walked in 360-minute chunks). A
weekly or monthly schedule whose latest slot has no successful run since (the dispatched run
failed, or a scheduler run failed) is dispatched again, at most twice per slot (#839). The
dispatched run is an ordinary Pipeline run (same plan, authorization and concurrency), so
a scheduled run and a manual run are the same thing. ``schedule: null`` or ``[]`` means
manual only.

An entry may name release dates instead of a cron (#1096):

    schedule:
      - release: {after_minutes: 90}   # source_key (default: this source), kpi_key, dataset_key narrow the rows
        run: "landing only: inspect, extract and verify landing"

Its slots are the ``release_at`` times of the matching rows of ``warehouse/seeds/release_calendar.csv`` plus
``after_minutes`` (0 to 1440), one slot per distinct time. Such an entry is due, caught up, counted for O46 and shown
as the next run exactly like a weekly cron slot; O46 counts its real dates, so two slots past Landing fewer than
7 days apart are refused, and a source cannot mix it with a cron entry past Landing.
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import pairwise
import json
import os
from pathlib import Path
import time

import requests

from ingestion.common.report import annotate, step_summary

# GitHub's API answers a read with a 5xx now and then (scheduler run 47687394645: 502 Bad Gateway on one page of
# the catch-up history, so the run failed and opened alert #3565). A read is repeated after these pauses; a write
# (a dispatch) is never repeated, because a lost answer may hide a started run.
READ_RETRY_PAUSES = (5, 20)
READ_RETRY_STATUSES = {429, 500, 502, 503, 504}

FIELDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))
RELEASE_CALENDAR = Path(__file__).resolve().parents[2] / "warehouse" / "seeds" / "release_calendar.csv"
RELEASE_KEYS = {"source_key", "kpi_key", "dataset_key", "after_minutes"}


def _field(spec: str, low: int, high: int) -> set[int]:
    values: set[int] = set()
    for part in spec.split(","):
        part, _, step = part.partition("/")
        if part == "*":
            start, end = low, high
        elif "-" in part:
            start, end = (int(x) for x in part.split("-"))
        else:
            start = end = int(part)
        if not (low <= start <= end <= high or (high == 6 and end == 7)):
            raise ValueError(f"cron value out of range: {spec}")
        values.update(range(start, end + 1, int(step or 1)))
    return {0 if high == 6 and v == 7 else v for v in values}


def parse(cron: str) -> list[set[int]]:
    parts = cron.split()
    if len(parts) != 5:
        raise ValueError(f"cron needs 5 fields: {cron!r}")
    return [_field(p, lo, hi) for p, (lo, hi) in zip(parts, FIELDS, strict=False)]


def matches(fields: list[set[int]], when: datetime) -> bool:
    minute, hour, day, month, weekday = fields
    return (
        when.minute in minute
        and when.hour in hour
        and when.day in day
        and when.month in month
        and (when.weekday() + 1) % 7 in weekday
    )


def due(cron: str, now: datetime, window_minutes: int = 60) -> bool:
    """True when the cron time fell in (now - window, now]."""
    fields = parse(cron)
    start = now.replace(second=0, microsecond=0)
    return any(matches(fields, start - timedelta(minutes=m)) for m in range(window_minutes))


@cache
def _calendar() -> tuple[dict[str, str], ...]:
    """The rows of release_calendar.csv (read once per process; stdlib only: the scheduler job has no pandas)."""
    with RELEASE_CALENDAR.open(encoding="utf-8", newline="") as handle:
        return tuple(csv.DictReader(handle))


def release_times(entry: dict) -> list[datetime]:
    """The sorted, distinct slots of a ``release:`` entry: matching release_at + after_minutes (UTC minutes)."""
    spec = entry["release"]
    if not isinstance(spec, dict) or not set(spec) <= RELEASE_KEYS:
        raise ValueError(f"release needs a mapping of {sorted(RELEASE_KEYS)}, not {spec!r}")
    after = spec.get("after_minutes", 0)
    if not isinstance(after, int) or isinstance(after, bool) or not 0 <= after <= 1440:
        raise ValueError(f"release after_minutes must be 0-1440, not {after!r}")
    want = {"source_key": entry["source"], **{k: v for k, v in spec.items() if k != "after_minutes"}}
    out = set()
    for row in _calendar():
        if all(str(row.get(k) or "") == str(v) for k, v in want.items()):
            at = datetime.strptime(row["release_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
            out.add(at + timedelta(minutes=after))
    if not out:
        raise ValueError(f"release {spec!r} matches no row of {RELEASE_CALENDAR.name}")
    return sorted(out)


def entry_due(entry: dict, end: datetime, minutes: int) -> bool:
    """True when a slot of the entry (cron or release) fell in (end - minutes, end]."""
    if "release" not in entry:
        return due(str(entry["cron"]), end, minutes)
    start = end.replace(second=0, microsecond=0)
    return any(start - timedelta(minutes=minutes) < t <= start for t in release_times(entry))


def entry_last_slot(entry: dict, end: datetime) -> datetime | None:
    """The latest slot of the entry at or before ``end`` within CATCH_UP_DAYS (last_slot for a cron)."""
    if "release" not in entry:
        return last_slot(str(entry["cron"]), end)
    floor = end - timedelta(days=CATCH_UP_DAYS + 1)
    return max((t for t in release_times(entry) if floor <= t <= end), default=None)


def entry_next_slot(entry: dict, start: datetime) -> datetime | None:
    """The earliest slot strictly after ``start`` (next_slot for a cron; any later release date)."""
    if "release" not in entry:
        return next_slot(str(entry["cron"]), start)
    return min((t for t in release_times(entry) if t > start), default=None)


def entry_periodic(entry: dict) -> bool:
    """Whether a missed slot is caught up (#839): weekly or monthly crons and every release entry."""
    return "release" in entry or periodic(str(entry["cron"]))


def entries(config: dict) -> list[dict]:
    out = []
    for source, cfg in config["sources"].items():
        for item in (cfg.get("extraction") or {}).get("schedule") or []:
            out.append({"source": source, **item})
    for item in config["platform"].get("schedule") or []:
        out.append({"source": "platform", **item})
    return out


def _inputs(entry: dict) -> dict:
    """Dispatch inputs of a schedule entry; parallel_jobs (1–8) only when declared."""
    inputs = {"source": entry["source"], "run": entry["run"], "filter": str(entry.get("filter") or "")}
    if entry.get("parallel_jobs"):
        inputs["parallel_jobs"] = str(entry["parallel_jobs"])
    return inputs


LANDING_ONLY = {"landing.inspect", "landing.extract", "landing.verify"}  # no catalog calls: not limited by O46
WEEKLY_YEAR = 2027  # any year: the weekly limit is checked on every 7-day window of it and of the turn into the next


def _days(fields: list[set[int]]) -> list[int]:
    """Runs per day of WEEKLY_YEAR and the first week of the next (day and weekday must both match, as in matches)."""
    minute, hour, day, month, weekday = fields
    start = datetime(WEEKLY_YEAR, 1, 1, tzinfo=UTC)
    out = []
    for n in range(366 + 7):
        when = start + timedelta(days=n)
        hit = when.day in day and when.month in month and (when.weekday() + 1) % 7 in weekday
        out.append(len(minute) * len(hour) if hit else 0)
    return out


def weekly_problems(config: dict, plan) -> list[str]:
    """O46 (weekly until production use): at most one scheduled run past Landing per source in any 7 days."""
    per_source: dict[str, list[int]] = {}
    released: dict[str, list[datetime]] = {}  # release entries count on their real dates
    for e in entries(config):
        try:
            steps = plan(e["source"], e.get("run", ""), config)
            if "release" in e:
                times = release_times(e)
            else:
                days = _days(parse(str(e.get("cron", ""))))
        except (ValueError, SystemExit, KeyError):
            continue  # reported by validate
        if set(steps) <= LANDING_ONLY:
            continue
        if "release" in e:
            released.setdefault(e["source"], []).extend(times)
            continue
        counts = per_source.setdefault(e["source"], [0] * len(days))
        per_source[e["source"]] = [a + b for a, b in zip(counts, days, strict=True)]
    problems = []
    for source, times in sorted(released.items()):
        if source in per_source:
            problems.append(f"{source}: a release entry and a cron entry both go past Landing (O46 cannot count them)")
            continue
        dates = sorted({t.date() for t in times})
        close = [f"{a} and {b}" for a, b in pairwise(dates) if (b - a).days < 7]
        if len(dates) < len(times) or close:
            first = close[0] if close else "two slots on one day"
            problems.append(
                f"{source}: release slots past Landing fewer than 7 days apart ({first});"
                " at most 1 a week until production use (O46)"
            )
    for source, counts in sorted(per_source.items()):
        most = max(sum(counts[i : i + 7]) for i in range(len(counts) - 6))
        if most > 1:
            problems.append(
                f"{source}: {most} scheduled runs past Landing within 7 days;"
                " at most 1 a week until production use (O46)"
            )
    return problems


def validate(config: dict, plan) -> list[str]:
    """Problems with declared schedules (used by the check job and before dispatching)."""
    problems = []
    for e in entries(config):
        try:
            if ("cron" in e) == ("release" in e):
                raise ValueError("needs exactly one of cron and release")
            if "release" in e:
                release_times(e)
            else:
                parse(str(e.get("cron", "")))
            plan(e["source"], e.get("run", ""), config)
            if e.get("parallel_jobs") is not None and e["parallel_jobs"] not in range(1, 9):
                raise ValueError(f"parallel_jobs must be 1-8, not {e['parallel_jobs']!r}")
        except (ValueError, SystemExit, KeyError) as exc:
            problems.append(f"{e.get('source')}: {e.get('run')!r}: {exc}")
    return problems + weekly_problems(config, plan)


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


CATCH_UP_ATTEMPTS = 2  # runs per weekly/monthly slot before the alert issue is the only signal
CATCH_UP_DAYS = 32  # how far back the latest slot of a periodic schedule is searched


def periodic(cron: str) -> bool:
    """A schedule that does not fire every day (day-of-month or weekday restricted)."""
    _, _, day, _, weekday = parse(cron)
    return len(day) < 31 or len(weekday) < 7


def last_slot(cron: str, end: datetime) -> datetime | None:
    """The latest cron minute at or before ``end`` within CATCH_UP_DAYS."""
    fields = parse(cron)
    day = end.replace(second=0, microsecond=0)
    for back in range(CATCH_UP_DAYS + 1):
        date = day - timedelta(days=back)
        for hour in sorted(fields[1], reverse=True):
            for minute in sorted(fields[0], reverse=True):
                when = date.replace(hour=hour, minute=minute)
                if when <= end and matches(fields, when):
                    return when
    return None


def next_slot(cron: str, start: datetime) -> datetime | None:
    """The earliest cron minute strictly after ``start`` within CATCH_UP_DAYS (mirror of last_slot)."""
    fields = parse(cron)
    day = start.replace(second=0, microsecond=0)
    for forward in range(CATCH_UP_DAYS + 1):
        date = day + timedelta(days=forward)
        for hour in sorted(fields[1]):
            for minute in sorted(fields[0]):
                when = date.replace(hour=hour, minute=minute)
                if when > start and matches(fields, when):
                    return when
    return None


def next_runs(config: dict, now: datetime) -> dict[str, str]:
    """Per scheduled source (not platform), its next scheduled run as ISO 8601 UTC ('%Y-%m-%dT%H:%MZ')."""
    out = {}
    for source, cfg in config["sources"].items():
        items = (cfg.get("extraction") or {}).get("schedule") or []
        slots = [entry_next_slot({"source": source, **item}, now) for item in items]
        slots = [s for s in slots if s is not None]
        if slots:
            out[source] = min(slots).strftime("%Y-%m-%dT%H:%MZ")
    return dict(sorted(out.items()))


LATE_GRACE = timedelta(days=1)  # a run's jobs stop within 6 h; a failed weekly or monthly slot is dispatched again


def due_loads(config: dict, plan, now: datetime) -> dict[str, str | None]:
    """Per source with a schedule entry whose run reaches ``bronze.verify`` (the step that writes the source's
    gold.coverage ``checked_at``): the newest slot of those entries at or before ``now - LATE_GRACE`` as ISO 8601
    UTC ('%Y-%m-%dT%H:%MZ'); None when no slot fell within CATCH_UP_DAYS before that. Basis of status.json ``late``."""
    found: dict[str, list[datetime]] = {}
    end = now - LATE_GRACE
    for e in entries(config):
        if e["source"] == "platform":
            continue
        try:
            steps = plan(e["source"], e.get("run", ""), config)
            slot = entry_last_slot(e, end)
        except (ValueError, SystemExit, KeyError):
            continue  # reported by validate
        if "bronze.verify" not in steps:
            continue
        found.setdefault(e["source"], [])
        if slot is not None:
            found[e["source"]].append(slot)
    return {s: max(v).strftime("%Y-%m-%dT%H:%MZ") if v else None for s, v in sorted(found.items())}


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


def catch_up(config: dict, end: datetime, start: datetime, repo: str, token: str) -> list[dict]:
    """Weekly/monthly entries whose latest slot before this window has no successful run (#839).

    Slots inside this run's window are left to the normal path. A slot is dispatched again when
    no run since it succeeded or is still queued/running, and fewer than CATCH_UP_ATTEMPTS runs
    started since it (so a run that keeps failing is retried once, not every 30 minutes)."""
    slots = []
    for e in entries(config):
        try:
            if not entry_periodic(e):
                continue
            slot = entry_last_slot(e, end)
        except (ValueError, KeyError):
            continue  # reported by validate
        if slot is None or slot > start:
            continue
        slots.append((e, slot))
    if not slots:
        return []
    runs = pipeline_runs(repo, token, min(slot for _, slot in slots), end)
    due_again = []
    for e, slot in slots:
        since = [r for r in runs.get(f"Pipeline · {e['source']} · {e['run']}", []) if _minute(r["created_at"]) >= slot]
        if any(r.get("conclusion") == "success" or r.get("status") != "completed" for r in since):
            continue
        if len(since) < CATCH_UP_ATTEMPTS:
            due_again.append({**e, "slot": slot.isoformat(timespec="minutes"), "runs_since": len(since)})
    return due_again


def _dispatch(repo: str, token: str, inputs: dict) -> str | None:
    """Start a Pipeline run; None on success, else the reason."""
    try:
        response = requests.post(
            f"https://api.github.com/repos/{repo}/actions/workflows/pipeline.yml/dispatches",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            json={"ref": "main", "inputs": inputs},
            timeout=30,
        )
    except requests.RequestException as error:
        return f"{type(error).__name__}: {error}"[:200]
    return None if response.status_code == 204 else response.text[:200]


def main(config: dict, plan, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    problems = validate(config, plan)
    started, skipped = [], []
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    end, minutes, gap, start = window(repo, token, now)
    chunks = _windows(end, start, minutes, gap)
    for e in entries(config):
        for chunk_end, chunk_minutes in chunks:
            try:
                if not entry_due(e, chunk_end, chunk_minutes):
                    continue
            except (ValueError, KeyError):  # an invalid entry is reported by validate, never dispatched
                break
                continue
            inputs = _inputs(e)
            if not repo or not token:
                skipped.append({**inputs, "reason": "no GITHUB_REPOSITORY/GITHUB_TOKEN"})
                break
            reason = _dispatch(repo, token, inputs)
            (started if reason is None else skipped).append({**inputs, **({"reason": reason} if reason else {})})
            break
    caught_up = []
    if repo and token:
        try:
            window_start = start or end - timedelta(minutes=minutes)
            just_started = {(i["source"], i["run"]) for i in started}
            again = [
                e
                for e in catch_up(config, end, window_start, repo, token)
                if (e["source"], e["run"]) not in just_started
            ]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            again = []
            skipped.append({"catch_up": "not checked", "reason": f"{type(error).__name__}: {error}"[:200]})
        for e in again:
            inputs = _inputs(e)
            reason = _dispatch(repo, token, inputs)
            item = {**inputs, "slot": e["slot"], "runs_since": e["runs_since"]}
            (caught_up if reason is None else skipped).append({**item, **({"reason": reason} if reason else {})})
    summary = {
        "at": now.isoformat(timespec="minutes"),
        "window": {"end": end.isoformat(timespec="minutes"), "chunks": len(chunks), "gap_minutes": gap},
        "started": started,
        "caught_up": caught_up,
        "skipped": skipped,
        "invalid_schedules": problems,
    }
    annotate("error" if skipped or problems else "notice", "scheduler", summary)
    step_summary(f"## scheduler\n\n```json\n{json.dumps(summary, indent=2, ensure_ascii=False)}\n```\n")
    return 1 if skipped or problems else 0
