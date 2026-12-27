"""The kept count of a month and what it forbids; read from catalog_budget.yaml.

Moved here from ingestion/common/catalog_budget.py by OPER-023.
Holds, unchanged: config, cycle_start, ceiling, full_build, refusable, OVERRIDE_ENV, override, STATE_KEY,
WRITE_ATTEMPTS, FULL_BUILD_SELECTORS, MemoryStore, R2Store, fresh, current, _stamp, _update, check,
claim_full_build, block_retries, retry_blocked, record, _refused.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import cache
import json
import os
from pathlib import Path
from typing import Any

import yaml

CONFIG_FILE = Path(__file__).resolve().parents[1] / "catalog_budget.yaml"

STATE_KEY = "_control/platform/catalog_operations.json"  # lakehouse bucket

OVERRIDE_ENV = "CATALOG_BUDGET_OVERRIDE"  # "true": the owner lifts the cycle threshold and the daily build limit

WRITE_ATTEMPTS = 6  # compare-and-swap rounds of one update

FULL_BUILD_SELECTORS = {"", "fqn:*"}


@cache
def config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_FILE.read_text())


def cycle_start(now: datetime, day: int | None = None) -> date:
    """First day of the billing cycle holding ``now`` (UTC): the ``cycle_start_day`` of this or the previous month."""
    day = day or int(config()["cycle_start_day"])
    if now.day >= day:
        return date(now.year, now.month, day)
    year, month = (now.year, now.month - 1) if now.month > 1 else (now.year - 1, 12)
    return date(year, month, day)


def ceiling(activity: str) -> int:
    ceilings = config()["ceilings"]
    return int(ceilings.get(activity, ceilings["default"]))


def full_build(activity: str, selector: str, models: int = 0) -> bool:
    """A full shared model build: silver_gold.build with ``fqn:*``, or a changed-only build (no filter) whose plan
    rebuilds at least ``full_build_models`` models (``models``: the plan's count). A changed-only build that rebuilds
    fewer, or none, is not one."""
    if activity != "silver_gold.build":
        return False
    words = selector.replace(",", " ").split()
    if words == ["fqn:*"]:
        return True
    return not words and models >= int(config()["full_build_models"])


def refusable(source: str, activity: str) -> bool:
    """Whether ``activity`` of ``source`` does not start at ``refuse_at``: guarded, or data loading (yaml)."""
    cfg = config()
    return activity in cfg["guarded"] or activity in cfg["loading"] or f"{source}:{activity}" in cfg["loading"]


def override() -> bool:
    return os.environ.get(OVERRIDE_ENV, "").strip().lower() == "true"


# ----------------------------------------------------------------------------- state store


class MemoryStore:
    """The state object in memory, with ETags like R2: for BUDGET_CASES and local trials."""

    def __init__(self, state: dict | None = None, fail_reads: bool = False):
        self.body = None if state is None else json.dumps(state)
        self.version = 0 if state is None else 1
        self.fail_reads = fail_reads
        self.writes = 0
        self.interleave = None  # a callable run once before the next write (a concurrent job's update)

    def read(self) -> tuple[dict | None, str | None]:
        if self.fail_reads:
            raise OSError("state not readable")
        return (None, None) if self.body is None else (json.loads(self.body), str(self.version))

    def write(self, state: dict, etag: str | None) -> bool:
        if self.interleave is not None:
            run, self.interleave = self.interleave, None
            run()
        if (etag is None and self.body is not None) or (etag is not None and etag != str(self.version)):
            return False  # 412 Precondition Failed
        self.body, self.version, self.writes = json.dumps(state), self.version + 1, self.writes + 1
        return True


class R2Store:
    """``STATE_KEY`` in the lakehouse bucket. Writes are conditional (If-Match on the ETag read, If-None-Match for
    the first), so two jobs that update at once never lose a count: the loser reads again and retries."""

    def __init__(self, client=None):
        from ingestion.common import r2

        self.client = client or r2.storage_client()
        self.bucket = r2.req("STORAGE_LAKEHOUSE_BUCKET_NAME")

    def read(self) -> tuple[dict | None, str | None]:
        try:
            got = self.client.get_object(Bucket=self.bucket, Key=STATE_KEY)
        except self.client.exceptions.NoSuchKey:
            return None, None
        return json.loads(got["Body"].read()), got["ETag"]

    conditional = True  # False once R2 refused the condition headers: then the last writer wins (a small undercount)

    def write(self, state: dict, etag: str | None) -> bool:
        from botocore.exceptions import ClientError

        condition = ({"IfMatch": etag} if etag else {"IfNoneMatch": "*"}) if self.conditional else {}
        body = json.dumps(state, indent=1, sort_keys=True).encode()
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=STATE_KEY, Body=body, ContentType="application/json", **condition
            )
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in ("PreconditionFailed", "ConditionalRequestConflict") or status in (409, 412):
                return False
            if condition and (code == "NotImplemented" or status == 501):
                self.conditional = False
                return self.write(state, etag)
            raise
        return True


def fresh(cycle: date, previous: dict | None = None) -> dict:
    state = {
        "cycle_start": cycle.isoformat(),
        "free": int(config()["free_per_cycle"]),
        "refuse_at": int(config()["refuse_at"]),
        "total": 0,
        "pyiceberg": 0,
        "duckdb": 0,
        "by_activity": {},
        "full_builds": [],
    }
    if previous:
        state["previous_cycle"] = {k: previous.get(k) for k in ("cycle_start", "total", "pyiceberg", "duckdb")}
    return state


def current(state: dict | None, cycle: date) -> dict:
    """The state of ``cycle``: the stored one, or a new one (the stored one's totals kept as previous_cycle)."""
    if state and state.get("cycle_start") == cycle.isoformat():
        return state
    return fresh(cycle, state)


def _stamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def _update(store, change, now: datetime) -> dict:
    """Read, change, write back if nobody wrote in between; else again (WRITE_ATTEMPTS)."""
    cycle = cycle_start(now)
    for _ in range(WRITE_ATTEMPTS):
        stored, etag = store.read()
        state = current(stored, cycle)
        change(state)
        state["updated_at"] = _stamp(now)
        if store.write(state, etag):
            return state
    raise RuntimeError(f"{STATE_KEY}: {WRITE_ATTEMPTS} concurrent updates in a row; not recorded")


def check(store, activity: str, now: datetime, lifted: bool = False, source: str = "") -> dict:
    """Whether ``activity`` may start: {"allowed": bool, "reason", "cycle_start", "total", ...}. Not refusable: allowed
    without reading the state. A full model build is limited per day separately, by ``claim_full_build``."""
    cfg = config()
    if not refusable(source, activity):
        return {"allowed": True, "reason": "not guarded"}
    cycle = cycle_start(now)
    try:
        stored, _ = store.read()
    except Exception as error:  # an unreadable budget is no budget: refuse, as R2 itself is then unusable
        out = {"allowed": lifted, "reason": f"state unreadable: {type(error).__name__}: {str(error)[:200]}"}
        return {**out, "override": lifted}
    state = current(stored, cycle)
    out = {
        "cycle_start": state["cycle_start"],
        "total": state["total"],
        "refuse_at": int(cfg["refuse_at"]),
        "free": int(cfg["free_per_cycle"]),
        "ceiling": ceiling(activity),
        "override": lifted,
    }
    if state["total"] >= int(cfg["refuse_at"]):
        if not lifted:
            return {**out, "allowed": False, "reason": "cycle total at or above refuse_at"}
        return {**out, "allowed": True, "reason": "override"}
    return {**out, "allowed": True, "reason": "ok"}


def claim_full_build(store, now: datetime, run: str = "", lifted: bool = False, models: int = 0) -> dict:
    """Take today's (UTC) full-build slot, just before dbt runs: {"allowed": bool, "reason", "full_builds_today"}.
    Refused once ``full_builds_per_day`` were claimed today, unless lifted. Read and append in one compare-and-swap
    round, so two builds never both take the last slot."""
    limit = int(config()["full_builds_per_day"])
    today = now.astimezone(UTC).date().isoformat()
    cycle = cycle_start(now)
    for _ in range(WRITE_ATTEMPTS):
        stored, etag = store.read()
        state = current(stored, cycle)
        started = [b for b in state["full_builds"] if b["at"].startswith(today)]
        out = {"full_builds_today": started, "full_builds_per_day": limit, "models": models, "override": lifted}
        if len(started) >= limit and not lifted:
            refused = {**out, "allowed": False, "reason": "a full shared model build already ran today (UTC)"}
            if state.get("no_retry_on") == today:
                return refused
            state["no_retry_on"] = today  # the next scheduled build is refused before it plans
            if store.write(state, etag):
                return refused
            continue
        entry = {"at": _stamp(now), "run": run, "models": models, **({"override": True} if lifted else {})}
        state["full_builds"].append(entry)
        state["updated_at"] = _stamp(now)
        if store.write(state, etag):
            return {**out, "allowed": True, "reason": "override" if len(started) >= limit else "ok"}
    raise RuntimeError(f"{STATE_KEY}: {WRITE_ATTEMPTS} concurrent updates in a row; full build not claimed")


def block_retries(store, now: datetime) -> None:
    """No further scheduled changed-only build today once the day's full builds are used: it would be refused."""
    today = now.astimezone(UTC).date().isoformat()
    limit = int(config()["full_builds_per_day"])

    def block(state: dict) -> None:
        if sum(b["at"].startswith(today) for b in state["full_builds"]) >= limit:
            state["no_retry_on"] = today

    _update(store, block, now)


def retry_blocked(store, now: datetime) -> bool:
    state, _ = store.read()
    today = now.astimezone(UTC).date().isoformat()
    return bool(state) and state.get("no_retry_on") == today


def record(store, activity: str, pyiceberg: int, duckdb: int, now: datetime) -> dict:
    """Add one activity run's catalog requests to the cycle's state; returns the new totals."""

    def add(state: dict) -> None:
        state["total"] += pyiceberg + duckdb
        state["pyiceberg"] += pyiceberg
        state["duckdb"] += duckdb
        entry = state["by_activity"].setdefault(activity, {"runs": 0, "requests": 0, "max_run": 0})
        entry["runs"] += 1
        entry["requests"] += pyiceberg + duckdb
        entry["max_run"] = max(entry["max_run"], pyiceberg + duckdb)

    state = _update(store, add, now)
    return {"cycle_start": state["cycle_start"], "total": state["total"], "free": state["free"]}


def _refused(source: str, activity: str, result: dict) -> None:
    from ingestion.common.report import annotate, step_summary

    result["how"] = (
        "the owner lifts it for one run with the Pipeline input catalog_budget_override (Dev, Ops: the repository "
        "variable CATALOG_BUDGET_OVERRIDE=true); settings in ingestion/common/catalog_budget.yaml"
    )
    annotate("error", f"{source} {activity} refused: catalog budget", result)
    step_summary(f"## {source} {activity} · refused: catalog budget\n\n```json\n{json.dumps(result, indent=2)}\n```\n")
