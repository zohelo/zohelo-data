"""The state of every source and step in _control/health.json (OPER-006, OPER-007, OPER-010).

The same run keeps _control/runs.json, one line per run and source of the last 12 weeks: the portal cannot open the
thousands of single records for its grid of weeks (PORT-004) and the last runs of a source (PORT-005).
"""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import json
import os
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
import requests

from ingestion.common.r2 import s3
from ingestion.common.report import annotate
from ops.alerts.cause import open_alerts
from ops.runs.quiet_days import quiet_days
from ops.runs.record import FOLDER

FILE = "_control/health.json"
STATES = "_control/state/"
HOLDS = f"{STATES}holds/"
RUNS = "_control/runs.json"
ORDER = ("ended", "on hold", "waiting", "failed", "late", "good")  # the first of them counts
WORST = ("failed", "stopped by the system", "stopped by a person", "not started", "good")  # results of the steps
KEPT = timedelta(days=84)  # the runs in RUNS
LATE = timedelta(days=1)  # a planned time without a run of the source for so long was missed
READERS = 16  # files read at the same time
EMPTY = {"state": "", "since": "", "last_good": "", "last_failed": "", "next_run": "", "reason": "", "run": ""}


def health(
    records: list[dict[str, Any]],
    states: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    next_runs: dict[str, str] | None = None,
    full: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """{"made": now, "newest_record": time, "sources": [...]}, one entry per source and step:
    {"source", "step", "state", "since", "last_good", "last_failed", "next_run", "reason", "run"}; "step" is "" for the
    source as a whole. Times are "2026-12-24T12:58Z", "" when there is none; more fields may be added.

    records: as ops/runs/record.py writes them. states: what the state files say, each with "source", "state",
    "reason" and, when it is about one table, "table". state is one of these, and the first of them counts:
    "ended" (SRC-003), "on hold" (FETCH-006), "waiting" (a file or a permission that only the owner can give; the reason
    says what to do), "failed", "late", "good". From OPER-010 on the file also has "quiet" (ops/runs/quiet_days.py).
    before: the kept file; what the records do not name stays as it was. next_runs: source to its next run.
    full: source to the steps of its full run; without it all its steps that are known.

    A run ended at the "end" of its record. "since" is when the present state began, "run" the newest run. "stopped by
    the system" is failed; "stopped by a person" is no result and changes nothing. Of several jobs of one step in one
    run the worst counts. A source that failed is good again only when one later run holds every step of `full`, all
    good (OPER-007); a source that never failed is good."""
    kept = {(item["source"], item["step"]): dict(item) for item in (before or {}).get("sources", [])}
    for run in _by_run(records):
        steps = defaultdict(list)
        for item in run:
            steps[item["step"]].append(item)
        source = run[0]["source"]
        for step, items in steps.items():
            _after_run(kept.setdefault((source, step), _entry(source, step)), items)
        needed = (full or {}).get(source) or [step for name, step in kept if name == source and step]
        _after_run(kept.setdefault((source, ""), _entry(source, "")), run, whole=set(needed) <= set(steps))
    _with_states(kept, states, now)
    for (source, _), item in kept.items():
        item["next_run"] = (next_runs or {}).get(source, "")
    newest = max([(before or {}).get("newest_record", ""), *(_minute(item["end"]) for item in records)])
    return {
        "made": now,
        "newest_record": newest,
        "sources": [item for _, item in sorted(kept.items()) if item["state"]],
    }


def _entry(source: str, step: str) -> dict[str, Any]:
    """A source or step of which nothing is known yet. "ran" is what its runs alone say, "ended" the end of the last."""
    return {"source": source, "step": step, **EMPTY, "ended": "", "ran": {"state": "", "since": "", "reason": ""}}


def _minute(time: str) -> str:
    """For example "2026-12-24T12:58Z"."""
    return f"{time[:16]}Z" if time else ""


def _worst(records: list[dict[str, Any]]) -> dict[str, Any]:
    """The record with the worst result; a result without a place in WORST is as bad as "failed"."""
    return min(records, key=lambda item: WORST.index(item["result"]) if item["result"] in WORST else 0)


def by_person(run: str) -> bool:
    """True when a person stopped the run: a cancelled job of it has the note "The run was canceled by @<name>."."""
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    jobs = requests.get(f"https://api.github.com/repos/{repo}/actions/runs/{run}/jobs", headers=headers, timeout=30)
    jobs.raise_for_status()
    for job in jobs.json()["jobs"]:
        if job.get("conclusion") != "cancelled":
            continue
        notes = requests.get(
            f"https://api.github.com/repos/{repo}/check-runs/{job['id']}/annotations", headers=headers, timeout=30
        )
        notes.raise_for_status()
        if any(note["message"].startswith("The run was canceled by @") for note in notes.json()):
            return True
    return False


def _stopped(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records with the result a person gave: each "stopped by the system" is asked of GitHub (OPER-007)."""
    return [
        {**item, "result": "stopped by a person"}
        if item["result"] == "stopped by the system" and by_person(str(item["run"]))
        else item
        for item in records
    ]


def _by_run(records: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The records of each run and source, the run that ended last at the end; what a person stopped is no result."""
    found = defaultdict(list)
    for item in records:
        if item["result"] != "stopped by a person":
            found[item["run"], item["source"]].append(item)
    return sorted(found.values(), key=lambda run: max(item["end"] for item in run))


def _after_run(entry: dict[str, Any], records: list[dict[str, Any]], *, whole: bool = True) -> None:
    """Brings the entry to the state after this run of it. After a failure only a `whole` run makes it good again."""
    ended, worst, ran = max(item["end"] for item in records), _worst(records), entry["ran"]
    if ended < entry["ended"]:
        return  # known already
    entry["ended"], entry["run"] = ended, str(worst["run"])
    if worst["result"] != "good":
        entry["last_failed"] = _minute(worst["end"])
        since = ran["since"] if ran["state"] == "failed" else entry["last_failed"]
        entry["ran"] = {"state": "failed", "since": since, "reason": worst["reason"] or worst["result"]}
    elif whole or ran["state"] != "failed":
        entry["last_good"] = _minute(ended)
        since = ran["since"] if ran["state"] == "good" else entry["last_good"]
        entry["ran"] = {"state": "good", "since": since, "reason": ""}


def _with_states(kept: dict[tuple[str, str], dict[str, Any]], states: list[dict[str, Any]], now: str) -> None:
    """Writes the state of every entry: that of its runs, or for a source a worse one that a state file names."""
    said = {}
    for state in sorted(states, key=lambda state: ORDER.index(state["state"]), reverse=True):
        said[state["source"]] = state  # the worst one is the last
        kept.setdefault((state["source"], ""), _entry(state["source"], ""))
    for (source, step), entry in kept.items():
        state, ran = said.get(source), entry["ran"]
        if step or not state or (ran["state"] and ORDER.index(ran["state"]) <= ORDER.index(state["state"])):
            entry.update(ran)
            continue
        since = entry["since"] if entry["state"] == state["state"] else state.get("since") or now
        since = since if "T" in since else f"{since}T00:00Z"
        entry.update({"state": state["state"], "since": since, "reason": state["reason"]})


def runs(
    records: list[dict[str, Any]],
    now: str,
    before: dict[str, Any] | None = None,
    missed: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """{"made": now, "runs": [...]}, the newest first, one entry per run and source of the last 84 days:
    {"run": "77", "source": "nbp", "start", "end", "result", "reason"}; start is the first and end the last of its
    steps, result and reason are those of its worst step ("good" only when all are). before: the kept file; its entries
    stay, and new records of a run that it knows are added to them.

    missed: planned times without a start, {"source", "at"}: no run of the source began within 24 hours after its time.
    Each is an entry with "run": "", "result": "not started" and its time as start and end."""
    groups = defaultdict(list)
    not_started = [
        {"run": "", "source": item["source"], "start": item["at"], "end": item["at"], "result": "not started"}
        for item in missed or []
    ]
    for item in [*(before or {}).get("runs", []), *records, *not_started]:
        groups[item["run"], item["source"], "" if item["run"] else item["start"]].append(item)
    first = f"{datetime.fromisoformat(now) - KEPT:%Y-%m-%dT%H:%MZ}"
    lines = []
    for (run, source, _), items in groups.items():
        worst = _worst(items)
        start, end = min(_minute(item["start"]) for item in items), max(_minute(item["end"]) for item in items)
        reason = worst.get("reason", "")
        lines.append({"run": run, "source": source, "start": start, "end": end, "result": worst["result"]})
        lines[-1]["reason"] = reason
    lines = [line for line in lines if line["start"] >= first]
    return {"made": now, "runs": sorted(lines, key=lambda line: (line["start"], line["source"]), reverse=True)}


def read() -> dict[str, Any]:
    """The kept file; empty when there is none."""
    return _json(FILE) or {}


def main(now: str = "", next_runs: dict[str, str] | None = None, planned: list[dict[str, str]] | None = None) -> int:
    """Makes and keeps the file; when the records cannot be read, the old file stays with a warning and it ends 0.

    Only the records since the day before the newest one of the kept file are read. Of the files below STATES counts
    every object with a "reason": the file itself, an entry of its list or one of its values. Without "source" it
    belongs to "platform", without "state" it is "late", without "table" its name in the file is the table. A file of
    state/holds/ puts each of its "sources" on hold, reason "publisher on hold" (ops/runs/due.py).

    next_runs: source to its next run. planned: past times at which a run was planned, {"source", "at"}."""
    now = now or f"{datetime.now(UTC):%Y-%m-%dT%H:%MZ}"
    try:
        before, lines = read(), _json(RUNS)
        records = _records(before.get("newest_record", ""))
        records = _stopped(records)
        made = health(records, _states(), now, before, next_runs)
        quiet = _quiet(before.get("quiet"), now)
        if quiet:
            made["quiet"] = quiet
        lines = runs(records, now, lines)
        lines = runs([], now, lines, _missed(planned or [], lines["runs"]))
        for name, content in ((FILE, made), (RUNS, lines)):
            body = json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()
            s3().put_object(Bucket=_bucket(), Key=name, Body=body, ContentType="application/json")
    except (BotoCoreError, ClientError, RuntimeError) as fault:
        annotate("warning", "state of the platform not made", f"{type(fault).__name__}: {fault}")
    return 0


def _missed(planned: list[dict[str, str]], lines: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The planned times after which no run of the source began within a day; none from before the first known run."""
    began = [(line["source"], datetime.fromisoformat(line["start"])) for line in lines if line["run"]]
    if not began:
        return []
    first = min(at for _, at in began).date()
    found = []
    for item in planned:
        at = datetime.fromisoformat(item["at"])
        started = any(source == item["source"] and at <= start < at + LATE for source, start in began)
        if at.date() >= first and not started:
            found.append(item)
    return found


def _quiet(before: dict[str, Any] | None, now: str) -> dict[str, Any] | None:
    """The count of quiet days from the open alerts; the kept count when GitHub cannot say them."""
    try:
        alerts = open_alerts()
    except requests.HTTPError as fault:
        annotate("warning", "quiet days not counted", f"{type(fault).__name__}: {fault}")
        return before
    return quiet_days(alerts, before, now[:10])


def _bucket() -> str:
    return os.environ["STORAGE_LAKEHOUSE_BUCKET_NAME"]


def _json(key: str) -> Any:
    """The content of a file; None when there is none or when it is no JSON, which is a warning."""
    client = s3()
    try:
        return json.loads(client.get_object(Bucket=_bucket(), Key=key)["Body"].read())
    except client.exceptions.NoSuchKey:
        return None
    except ValueError:
        annotate("warning", "file is no JSON", key)
        return None


def _all(prefix: str, after: str = "") -> list[tuple[str, Any]]:
    """Every JSON file whose name begins with `prefix` and comes after `after`, with its content."""
    pages = s3().get_paginator("list_objects_v2").paginate(Bucket=_bucket(), Prefix=prefix, StartAfter=after)
    keys = [item["Key"] for page in pages for item in page.get("Contents", []) if item["Key"].endswith(".json")]
    with ThreadPoolExecutor(READERS) as readers:
        return [(key, content) for key, content in zip(keys, readers.map(_json, keys), strict=True) if content]


def _records(newest: str) -> list[dict[str, Any]]:
    """The records since the day before the newest known one; all when none is known."""
    day = f"{datetime.fromisoformat(newest) - timedelta(days=1):%Y-%m-%d}" if newest else ""
    return [content for _, content in _all(f"{FOLDER}/", f"{FOLDER}/{day}")]


def _states() -> list[dict[str, Any]]:
    """What the state files say, as `health` takes it."""
    found = []
    for key, content in _all(STATES):
        if key.startswith(HOLDS):
            hold = {"state": "on hold", "reason": "publisher on hold", "since": content["since"]}
            found += [{"source": source, **hold} for source in content["sources"]]
            continue
        entries = {"": content} if isinstance(content, dict) and "reason" in content else content
        named = entries.items() if isinstance(entries, dict) else (("", item) for item in entries)
        for name, item in named:
            if isinstance(item, dict) and "reason" in item:
                found.append({"source": "platform", "state": "late", **({"table": name} if name else {}), **item})
    return found
