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

import requests

from ingestion.common.report import annotate, step_summary
from ops.runs.holds import on_hold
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


def _tries(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The runs that count as tries: a run that a person stopped does not (OPER-007)."""
    from ops.runs.health import by_person  # loaded late: this job runs without the packages of the storage

    return [r for r in runs if not (r.get("conclusion") == "cancelled" and by_person(str(r["id"])))]


def catch_up(config: dict, end: datetime, start: datetime, repo: str, token: str) -> list[dict]:
    """Weekly/monthly entries whose latest slot before this window has no successful run (#839).

    Slots inside this run's window are left to the normal path. A slot is dispatched again when
    no run since it succeeded or is still queued/running, and fewer than CATCH_UP_ATTEMPTS tries
    since it (a run that a person stopped is no try; so a run that keeps failing is retried once,
    not every 30 minutes)."""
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
        tries = _tries(since)
        if len(tries) < CATCH_UP_ATTEMPTS:
            due_again.append(
                {**e, "slot": slot.isoformat(timespec="minutes"), "tries": f"{len(tries)} of {CATCH_UP_ATTEMPTS}"}
            )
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


def planned_times(config: dict, now: datetime) -> list[dict[str, str]]:
    """Per schedule entry of a source its newest slot that is at least a day old: {"source", "at"}."""
    found = []
    for e in entries(config):
        try:
            slot = entry_last_slot(e, now - LATE_GRACE)
        except (ValueError, KeyError):
            continue  # reported by validate
        if slot is not None and e["source"] != "platform":
            found.append({"source": e["source"], "at": slot.strftime("%Y-%m-%dT%H:%MZ")})
    return found


def _held(e: dict) -> dict:
    """What the summary says of an entry whose source is on hold."""
    return {**_inputs(e), "reason": "publisher on hold"}


def main(config: dict, plan, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    problems = validate(config, plan)
    started, skipped, held = [], [], []
    holds = on_hold()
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
            if e["source"] in holds:
                held.append(_held(e))
                break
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
            just_started = {(i["source"], i["run"]) for i in started + held}
            again = [
                e
                for e in catch_up(config, end, window_start, repo, token)
                if (e["source"], e["run"]) not in just_started
            ]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            again = []
            skipped.append({"catch_up": "not checked", "reason": f"{type(error).__name__}: {error}"[:200]})
        held += [_held(e) for e in again if e["source"] in holds]
        for e in (e for e in again if e["source"] not in holds):
            inputs = _inputs(e)
            reason = _dispatch(repo, token, inputs)
            item = {**inputs, "slot": e["slot"], "tries": e["tries"]}
            (caught_up if reason is None else skipped).append({**item, **({"reason": reason} if reason else {})})
    summary = {
        "at": now.isoformat(timespec="minutes"),
        "window": {"end": end.isoformat(timespec="minutes"), "chunks": len(chunks), "gap_minutes": gap},
        "started": started,
        "caught_up": caught_up,
        "skipped": skipped,
        "on_hold": held,
        "invalid_schedules": problems,
    }
    annotate("error" if skipped or problems else "notice", "scheduler", summary)
    step_summary(f"## scheduler\n\n```json\n{json.dumps(summary, indent=2, ensure_ascii=False)}\n```\n")
    from ops.runs import health  # loaded late: the check of the schedules runs without the packages of the storage

    health.main(now.strftime("%Y-%m-%dT%H:%MZ"), next_runs(config, now), planned_times(config, now))
    return 1 if skipped or problems else 0
