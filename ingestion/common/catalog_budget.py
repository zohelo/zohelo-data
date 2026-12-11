"""R2 Data Catalog operations budget (#3695): count, cap per run, refuse near the free cycle limit.

Catalog requests are billed per started million beyond 1 million in a billing cycle that starts on the 16th; a
cycle past it switched R2 off (unpaid invoice, Dec 2026). The settings are in ``catalog_budget.yaml`` next to this
file. Three guards, all in the shared run path (run.py, and the Dev and Ops runner below):

- **Count.** pyiceberg requests are counted by ``ingestion.common.r2`` (``CATALOG_CALLS``); DuckDB's own (dbt and
  every ``ATTACH ... TYPE iceberg``) through DuckDB's HTTP log (``enable_http_logging`` before the ATTACH, then
  ``duckdb_requests`` or, for dbt, the file the ``on-run-end`` hook ``catalog_requests_log`` writes), added to
  ``r2.DUCKDB_CATALOG_CALLS``. The activity annotation ``<source> <activity> catalog calls`` shows both.
- **Cycle budget.** One small JSON object in the lakehouse bucket, ``_control/platform/catalog_operations.json``
  (the ``_control/`` prefix the Landing activities already use for control files), keyed by the cycle's first day.
  ``record`` adds each activity's requests when it ends (compare-and-swap on the object's ETag, so concurrent jobs do
  not lose each other's counts). ``check`` runs before a guarded activity starts: at ``refuse_at`` it refuses unless
  the owner sets the override. It also lets at most ``full_builds_per_day`` full shared model builds start per UTC
  day, counted at the start. The count is a floor: a job killed before its end records nothing.
- **Run ceiling.** ``start`` sets the activity's ceiling; ``ceiling_reached`` tells the per-block loops to stop
  starting blocks, and r2's request hook raises ``r2.CatalogCeilingExceeded`` on the first catalog read past
  ``hard_stop_factor`` times the ceiling (never on a commit, so no commit is left in doubt).

``python -m ingestion.common.catalog_budget run <activity> <module> [args...]`` runs a Dev script (activity ``dev``,
dev.yml) or an Ops script (``ops.<script>``, ops.yml) with the same ceiling, check and record.
``budget_cases`` below asserts the logic against ``MemoryStore`` (``ops/repo_check.py``).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from functools import cache
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlsplit

import yaml

CONFIG_FILE = Path(__file__).with_suffix(".yaml")
STATE_KEY = "_control/platform/catalog_operations.json"  # lakehouse bucket
OVERRIDE_ENV = "CATALOG_BUDGET_OVERRIDE"  # "true": the owner lifts the cycle threshold and the daily build limit
REQUESTS_FILE_ENV = "ZOHELO_CATALOG_REQUESTS_FILE"  # where dbt's on-run-end hook writes DuckDB's catalog requests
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


def full_build(activity: str, selector: str) -> bool:
    """A full shared model build: silver_gold.build without a filter (changed-only) or with ``fqn:*``."""
    return activity == "silver_gold.build" and " ".join(selector.replace(",", " ").split()) in FULL_BUILD_SELECTORS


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


def check(store, activity: str, now: datetime, selector: str = "", lifted: bool = False, run: str = "") -> dict:
    """Whether ``activity`` may start: {"allowed": bool, "reason", "cycle_start", "total", ...}. Not guarded and not
    a full build: allowed without reading the state. A full build that is allowed is counted here, at its start."""
    cfg = config()
    is_full = full_build(activity, selector)
    if activity not in cfg["guarded"] and not is_full:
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
    over = state["total"] >= int(cfg["refuse_at"])
    if over and not lifted:
        return {**out, "allowed": False, "reason": "cycle total at or above refuse_at"}
    if is_full:
        today = now.astimezone(UTC).date().isoformat()
        started = [b for b in state["full_builds"] if b["at"].startswith(today)]
        out["full_builds_today"] = started
        if len(started) >= int(cfg["full_builds_per_day"]) and not lifted:
            return {**out, "allowed": False, "reason": "a full shared model build already started today (UTC)"}
        over = over or len(started) >= int(cfg["full_builds_per_day"])

        def count_build(state: dict) -> None:
            state["full_builds"].append({"at": _stamp(now), "run": run, **({"override": True} if lifted else {})})

        _update(store, count_build, now)
    return {**out, "allowed": True, "reason": "override" if over else "ok"}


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


# ----------------------------------------------------------------------------- this process

_activity: list[str] = []


def start(activity: str) -> None:
    """This process runs ``activity``: its ceiling applies (graceful in the loops, hard in r2's request hook)."""
    from ingestion.common import r2

    _activity[:] = [activity]
    r2.CATALOG_HARD_LIMIT = int(ceiling(activity) * float(config()["hard_stop_factor"]))


def requests_so_far() -> dict[str, int]:
    from ingestion.common import r2

    pyiceberg, duckdb = sum(r2.CATALOG_CALLS.values()), sum(r2.DUCKDB_CATALOG_CALLS.values())
    return {"pyiceberg": pyiceberg, "duckdb": duckdb, "total": pyiceberg + duckdb}


def ceiling_reached() -> bool:
    """True once this process's activity has sent its ceiling of catalog requests: start no new work."""
    return bool(_activity) and requests_so_far()["total"] >= ceiling(_activity[0])


def guard(source: str, activity: str, selector: str = "", store=None, now: datetime | None = None) -> bool:
    """Before an activity: start its ceiling and check the cycle budget. False (with an error annotation) when it
    must not start."""
    from ingestion.common.report import annotate, step_summary

    start(activity)
    if activity not in config()["guarded"] and not full_build(activity, selector):
        return True
    try:
        store = store or R2Store()
        run = os.environ.get("GITHUB_RUN_ID", "")
        result = check(store, activity, now or datetime.now(UTC), selector, override(), run)
    except Exception as error:  # no credentials, or the state not writable: refused, as R2 is then unusable too
        result = {"allowed": override(), "reason": f"budget not checked: {type(error).__name__}: {str(error)[:200]}"}
        result["override"] = override()
    if result["allowed"]:
        if result.get("override") or result["reason"] != "ok":
            annotate("warning", f"{source} {activity} catalog budget", result)
        return True
    result["how"] = (
        "the owner lifts it for one run with the Pipeline input catalog_budget_override (Dev, Ops: the repository "
        "variable CATALOG_BUDGET_OVERRIDE=true); settings in ingestion/common/catalog_budget.yaml"
    )
    annotate("error", f"{source} {activity} refused: catalog budget", result)
    step_summary(f"## {source} {activity} · refused: catalog budget\n\n```json\n{json.dumps(result, indent=2)}\n```\n")
    return False


def finish(source: str, activity: str, store=None, now: datetime | None = None) -> dict | None:
    """After an activity: add its requests to the cycle's state. Never fails the job (a warning instead)."""
    from ingestion.common.report import annotate

    counts = requests_so_far()
    if counts["total"] == 0:
        return None
    try:
        totals = record(store or R2Store(), activity, counts["pyiceberg"], counts["duckdb"], now or datetime.now(UTC))
    except Exception as error:
        annotate(
            "warning",
            f"{source} {activity} catalog budget not recorded",
            {**counts, "error": f"{type(error).__name__}: {str(error)[:300]}"},
        )
        return None
    if totals["total"] >= int(config()["refuse_at"]):
        annotate("warning", f"{source} {activity} catalog budget reached", totals)
    return totals


# ----------------------------------------------------------------------------- DuckDB's catalog requests


def enable_http_logging(con) -> None:
    """Log every HTTP request of this DuckDB database (DuckDB 2.0: in memory, read with duckdb_logs_parsed). Call it
    before the ATTACH, so the ATTACH's own requests count."""
    con.execute("CALL enable_logging('HTTP')")


def catalog_host(url: str | None = None) -> str:
    from ingestion.common import r2

    return urlsplit(url or r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")).netloc


# One row per method and URL (query cut off) of the requests to the catalog host; the dbt hook writes the same rows.
REQUESTS_SQL = """
select request.type as method, regexp_extract(request.url, '^[^?]*') as url, count(*) as requests
from duckdb_logs_parsed('HTTP')
where regexp_extract(request.url, '^[a-z]+://([^/?]+)', 1) = ?
group by all
"""


def classify(rows) -> dict[str, int]:
    """{kind: requests} from (method, url, requests) rows, kinds as r2.catalog_call_kind."""
    from ingestion.common import r2

    out: dict[str, int] = {}
    for method, url, n in rows:
        kind = r2.catalog_call_kind(str(method or ""), urlsplit(str(url)).path)
        out[kind] = out.get(kind, 0) + int(n)
    return out


def duckdb_requests(con, url: str | None = None) -> dict[str, int]:
    """DuckDB's requests to the catalog host so far, by kind; added to r2.DUCKDB_CATALOG_CALLS by the caller."""
    return classify(con.execute(REQUESTS_SQL, [catalog_host(url)]).fetchall())


def requests_file(path: Path) -> dict[str, int]:
    """The rows dbt's on-run-end hook ``catalog_requests_log`` wrote (JSON lines), by kind; {} without the file."""
    if not path.exists():
        return {}
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return classify((r["method"], r["url"], r["requests"]) for r in rows)


# ----------------------------------------------------------------------------- Dev and Ops runner


def run_module(activity: str, module: str, args: list[str]) -> int:
    """A Dev or Ops script (``module``) run in this process as ``activity`` (``dev``, ``ops.<script>``): its ceiling,
    the budget check when guarded, and its catalog requests annotated and recorded at the end."""
    import runpy

    where = os.environ.get("GITHUB_REF_NAME", "dev") if activity == "dev" else "ops"  # the branch of a Dev run
    if not guard(where, activity):
        return 3
    sys.argv = [module, *args]
    code = 0
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else (0 if stop.code is None else 1)
    finally:
        annotate_counts(where, activity)
        finish(where, activity)
    return code


def annotate_counts(source: str, activity: str) -> dict | None:
    """The activity's catalog requests, pyiceberg and DuckDB by kind, as a notice and in the step summary."""
    from ingestion.common import r2
    from ingestion.common.report import annotate, step_summary

    counts = requests_so_far()
    if counts["total"] == 0:
        return None
    summary = {
        **counts,
        "ceiling": ceiling(activity),
        "pyiceberg_by_kind": dict(sorted(r2.CATALOG_CALLS.items())),
        "duckdb_by_kind": dict(sorted(r2.DUCKDB_CATALOG_CALLS.items())),
    }
    level = "warning" if counts["total"] >= ceiling(activity) else "notice"
    annotate(level, f"{source} {activity} catalog calls", summary)
    step_summary(f"## {source} {activity} · R2 Data Catalog calls\n\n```json\n{json.dumps(summary, indent=2)}\n```\n")
    return summary


# ----------------------------------------------------------------------------- cases (ops/repo_check.py)


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def budget_cases() -> list[str]:
    """The budget logic against MemoryStore; returns the cases that do not hold (repo_check: catalog budget)."""
    problems: list[str] = []

    def expect(name: str, ok: bool) -> None:
        if not ok:
            problems.append(f"catalog_budget: {name}")

    refuse_at = int(config()["refuse_at"])
    expect("cycle of 15 Dec starts 16 Nov", cycle_start(_at("2026-12-15T23:59")) == date(2026, 11, 16))
    expect("cycle of 16 Dec starts 16 Dec", cycle_start(_at("2026-12-16T00:00")) == date(2026, 12, 16))
    expect("cycle of 3 Jan starts 16 Dec", cycle_start(_at("2027-01-03T10:00")) == date(2026, 12, 16))
    expect("full build: empty filter", full_build("silver_gold.build", " "))
    expect("full build: fqn:*", full_build("silver_gold.build", "fqn:*"))
    expect("not a full build: a selector", not full_build("silver_gold.build", "silver.nbp+"))
    expect("not a full build: another activity", not full_build("gold.publish", ""))

    store = MemoryStore()
    now = _at("2026-12-17T09:41")
    expect("unguarded activity reads nothing", check(MemoryStore(fail_reads=True), "bronze.load", now)["allowed"])
    expect("first guarded check on no state is allowed", check(store, "gold.publish", now)["allowed"])
    record(store, "gold.publish", 100, 0, now)
    record(store, "silver_gold.build", 2000, 4000, now)
    state, _ = store.read()
    expect("record adds pyiceberg and duckdb", state["total"] == 6100 and state["duckdb"] == 4000)
    build = state["by_activity"]["silver_gold.build"]
    expect("record counts runs", build == {"runs": 1, "requests": 6000, "max_run": 6000})

    # a concurrent job's record between this job's read and write is kept (compare-and-swap)
    store.interleave = lambda: record(store, "gold.facts", 7, 0, now)
    record(store, "gold.facts", 3, 0, now)
    state, _ = store.read()
    expect("concurrent records both count", state["by_activity"]["gold.facts"]["requests"] == 10)

    # the threshold refuses a guarded activity, the override lifts it, an unguarded one still runs
    record(store, "gold.observations", refuse_at - state["total"], 0, now)
    expect("refused at refuse_at", not check(store, "gold.observations", now)["allowed"])
    expect("override lifts refuse_at", check(store, "gold.observations", now, lifted=True)["allowed"])
    expect("unguarded runs past refuse_at", check(store, "landing.extract", now)["allowed"])

    # a new cycle starts from zero and keeps the last total
    later = _at("2027-01-16T00:05")
    expect("new cycle is allowed", check(store, "gold.observations", later)["allowed"])
    record(store, "gold.publish", 5, 0, later)
    state, _ = store.read()
    expect(
        "new cycle resets the total",
        state["cycle_start"] == "2027-01-16" and state["total"] == 5 and state["previous_cycle"]["total"] >= refuse_at,
    )

    # one full shared build a day, counted at the start; a filtered build is not one; the override lifts it
    store = MemoryStore()
    first = check(store, "silver_gold.build", _at("2026-12-17T09:41"), "", run="1")
    second = check(store, "silver_gold.build", _at("2026-12-17T21:00"), "fqn:*", run="2")
    filtered = check(store, "silver_gold.build", _at("2026-12-17T21:05"), "silver.nbp+", run="3")
    lifted = check(store, "silver_gold.build", _at("2026-12-17T22:00"), "", lifted=True, run="4")
    next_day = check(store, "silver_gold.build", _at("2026-12-18T00:10"), "", run="5")
    expect("first full build of the day starts", first["allowed"])
    expect("second full build of the day is refused", not second["allowed"])
    expect("a filtered build is not limited per day", filtered["allowed"])
    expect("override lifts the daily limit", lifted["allowed"])
    expect("next day's full build starts", next_day["allowed"])
    state, _ = store.read()
    expect("full builds are counted at their start", [b["run"] for b in state["full_builds"]] == ["1", "4", "5"])

    expect("unreadable state refuses", not check(MemoryStore(fail_reads=True), "gold.facts", now)["allowed"])
    expect("unreadable state, override", check(MemoryStore(fail_reads=True), "gold.facts", now, lifted=True)["allowed"])

    rows = [
        ("GET", "https://cat.example/acc/bucket/v1/config", 1),
        ("GET", "https://cat.example/acc/bucket/v1/acc_bucket/namespaces/gold/tables/dim_unit", 3),
        ("POST", "https://cat.example/acc/bucket/v1/acc_bucket/namespaces/gold/tables/dim_unit", 1),
        ("POST", "https://cat.example/acc/bucket/v1/acc_bucket/namespaces/gold/tables", 2),
        ("HEAD", "https://cat.example/acc/bucket/v1/acc_bucket/namespaces/gold", 4),
    ]
    got = classify(rows)
    expect(
        f"DuckDB requests classified {got}",
        got == {"config": 1, "load_table": 3, "commit": 1, "create_table": 2, "HEAD other": 4},
    )
    expect("ceiling default", ceiling("landing.extract") == int(config()["ceilings"]["default"]))
    return problems


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "run":
        sys.exit(run_module(sys.argv[2], sys.argv[3], sys.argv[4:]))
    raise SystemExit("usage: python -m ingestion.common.catalog_budget run <activity> <module> [args...]")
