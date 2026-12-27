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
from typing import Any

try:
    import ops.runs.record as record
except ModuleNotFoundError:
    record = None  # type: ignore

try:
    import botocore.exceptions
except ModuleNotFoundError:
    botocore = None  # type: ignore

import requests

from ingestion.common.report import annotate, step_summary
from ops.scheduler_parts.due_runs import CATCH_UP_DAYS, due, last_slot, next_slot, parse, periodic
from ops.scheduler_parts.starts import DISPATCH_RUN as DISPATCH_RUN
from ops.scheduler_parts.starts import _minute, _windows, pipeline_runs, window

RELEASE_CALENDAR = Path(__file__).resolve().parents[2] / "warehouse" / "seeds" / "release_calendar.csv"

RELEASE_KEYS = {"source_key", "kpi_key", "dataset_key", "after_minutes"}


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


def weekly_problems(config: dict[str, Any], plan: Any) -> list[str]:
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


def validate(config: dict[str, Any], plan: Any) -> list[str]:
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


CATCH_UP_ATTEMPTS = 2  # runs per weekly/monthly slot before the alert issue is the only signal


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


def due_loads(config: dict[str, Any], plan: Any, now: datetime) -> dict[str, str | None]:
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


def _dispatch_due_runs(
    config: dict[str, Any], plan: Any, now: datetime
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], datetime, int, int]:
    """Dispatch due schedule entries and return started, skipped, problems, end, chunks count, gap."""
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
            except (ValueError, KeyError):
                break
            inputs = _inputs(e)
            if not repo or not token:
                skipped.append({**inputs, "reason": "no GITHUB_REPOSITORY/GITHUB_TOKEN"})
                break
            reason = _dispatch(repo, token, inputs)
            (started if reason is None else skipped).append({**inputs, **({"reason": reason} if reason else {})})
            break
    return started, skipped, problems, end, len(chunks), gap


def _catch_up_entries(
    config: dict, end: datetime, window_start: datetime, repo: str, token: str
) -> list[dict[str, Any]]:
    """Find periodic entries to catch up."""
    try:
        return catch_up(config, end, window_start, repo, token)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return []


def _dispatch_caught_up(
    again: list[dict[str, Any]], repo: str, token: str, skipped: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Dispatch caught up entries."""
    caught_up = []
    for e in again:
        inputs = _inputs(e)
        reason = _dispatch(repo, token, inputs)
        item = {**inputs, "slot": e["slot"], "runs_since": e["runs_since"]}
        (caught_up if reason is None else skipped).append({**item, **({"reason": reason} if reason else {})})
    return caught_up


def _missed_runs(config: dict[str, Any], now: datetime, run_dict: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Compute missed runs for health and runs generation from records."""
    missed = []
    for e in entries(config):
        src = str(e.get("source", ""))
        if src == "platform" or not src:
            continue
        slot = entry_last_slot(e, now)
        if slot is not None:
            has_run = any(
                abs((datetime.fromisoformat(str(r.get("start", "")).replace("Z", "+00:00")) - slot).total_seconds())
                < 86400
                for r in run_dict
                if str(r.get("source", "")) == src and r.get("start")
            )
            if not has_run and (now - slot) <= timedelta(days=CATCH_UP_DAYS):
                missed.append({"source": src, "at": slot.isoformat(timespec="minutes") + "Z"})
    return missed


def _update_health_files(config: dict[str, Any], now: datetime) -> None:
    """Update health.json and runs.json."""
    if record is None:
        return
    try:
        from ops.runs import health

        now_str = now.isoformat(timespec="minutes") + "Z"
        kept = health.read()
        newest = str(kept.get("newest_record", ""))
        since_date = "2000-01-01"
        if newest:
            dt = health._parse_dt(newest) if hasattr(health, "_parse_dt") else None
            if dt is not None:
                since_date = (dt.date() - timedelta(days=1)).isoformat()
        recs = record.records(since_date)
        st = health.read_states()
        missed = _missed_runs(config, now, recs)
        h_data = health.health(recs, st, now_str, before=kept, next_runs=next_runs(config, now))
        r_data = health.runs(recs, now_str, before=kept, missed=missed)
        health.write_file(health.FILE, h_data)
        health.write_file(health.RUNS, r_data)
    except (
        requests.RequestException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        botocore.exceptions.ClientError,
    ) as fault:
        print(f"[warning] records unreadable: {type(fault).__name__}: {fault}")
        pass


def main(config: dict[str, Any], plan: Any, now: datetime | None = None) -> int:
    """Run scheduler for due and periodic runs and update health."""
    now = now or datetime.now(UTC)
    started, skipped, problems, end, chunks_len, gap = _dispatch_due_runs(config, plan, now)
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    caught_up = []
    if repo and token:
        window_start = end - timedelta(minutes=60)
        just_started = {(i["source"], i["run"]) for i in started}
        again = [
            e
            for e in _catch_up_entries(config, end, window_start, repo, token)
            if (e["source"], e["run"]) not in just_started
        ]
        caught_up = _dispatch_caught_up(again, repo, token, skipped)
    summary = {
        "at": now.isoformat(timespec="minutes"),
        "window": {"end": end.isoformat(timespec="minutes"), "chunks": chunks_len, "gap_minutes": gap},
        "started": started,
        "caught_up": caught_up,
        "skipped": skipped,
        "invalid_schedules": problems,
    }
    annotate("error" if skipped or problems else "notice", "scheduler", summary)
    step_summary(f"## scheduler\n\n```json\n{json.dumps(summary, indent=2, ensure_ascii=False)}\n```\n")
    _update_health_files(config, now)
    return 1 if skipped or problems else 0
