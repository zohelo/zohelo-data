"""R2 Data Catalog operations budget (#3695): count, cap per run, refuse near the free cycle limit.

Catalog requests are billed per started million beyond 1 million in a billing cycle that starts on the 16th; a
cycle past it switched R2 off (unpaid invoice, Dec 2026). The settings are in ``catalog_budget.yaml`` next to this
file. Three guards, all in the shared run path (run.py, and the Dev and Ops runner below):

- **Count.** pyiceberg requests are counted by ``ingestion.common.r2`` (``CATALOG_CALLS``); DuckDB's own (dbt and
  every ``ATTACH ... TYPE iceberg``) through DuckDB's HTTP log, kept in files, not in memory (``enable_http_logging``
  before the ATTACH, then ``duckdb_requests``; for dbt the plugin ``warehouse/dbt_http_log.py`` logs to the folder
  ``warehouse/build.py`` names and reads with ``logged_requests`` after the command: no dbt macro or hook, so the
  shared build digest of warehouse/changed.py is untouched), added to ``r2.DUCKDB_CATALOG_CALLS``. The activity
  annotation ``<source> <activity> catalog calls`` shows both.
- **Cycle budget.** One small JSON object in the lakehouse bucket, ``_control/platform/catalog_operations.json``
  (the ``_control/`` prefix the Landing activities already use for control files), keyed by the cycle's first day.
  ``record`` adds each activity's requests when it ends (compare-and-swap on the object's ETag, so concurrent jobs do
  not lose each other's counts). ``check`` runs before a guarded or a data loading activity starts: at ``refuse_at``
  it refuses unless the owner sets the override. ``claim_full_build`` lets at most ``full_builds_per_day`` full shared
  model builds start per UTC day: warehouse/build.py claims the slot just before dbt runs, for ``fqn:*`` or a
  changed-only plan of at least ``full_build_models`` models, so a build that rebuilds little, or fails before dbt
  runs, takes no slot.
  The count is a floor: a job killed before its end records nothing.
  The file of each month, ``_control/cost/requests/<yyyy-mm>.json``, adds the same requests by source and step and by
  day; a forecast above ``goal_per_month`` gives one warning that names the three largest causes. The same file
  holds the receipts read one by one by source and step (``receipts``), and per table the largest count of reads by
  one run that read it more than once (``read_twice``).
- **Run ceiling.** ``start`` sets the activity's ceiling; ``ceiling_reached`` tells the per-block loops to stop
  starting blocks, and r2's request hook raises ``r2.CatalogCeilingExceeded`` on the first catalog read past
  ``hard_stop_factor`` times the ceiling (never on a commit, so no commit is left in doubt). The hard stop applies
  to guarded activities and to those with a measured ceiling; the others are only counted. ``bookkeeping()`` lifts
  it while a build records its fingerprints, so a stop there cannot leave models unrecorded (a rebuild loop).

``python -m ingestion.common.catalog_budget run <activity> <module> [args...]`` runs a Dev script (activity ``dev``,
dev.yml) or an Ops script (``ops.<script>``, ops.yml) with the same ceiling, check and record.
``budget_cases`` below asserts the logic against ``MemoryStore`` (``ops/repo_check.py``).
"""

from __future__ import annotations

import calendar
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

import botocore.exceptions

from ingestion.common.budget_parts.count import HTTP_LOG_ENV as HTTP_LOG_ENV
from ingestion.common.budget_parts.count import classify, enable_http_logging, logged_requests
from ingestion.common.budget_parts.count import duckdb_requests as duckdb_requests
from ingestion.common.budget_parts.count import http_logging_sql as http_logging_sql
from ingestion.common.budget_parts.stop import OVERRIDE_ENV as OVERRIDE_ENV
from ingestion.common.budget_parts.stop import STATE_KEY as STATE_KEY
from ingestion.common.budget_parts.stop import (
    MemoryStore,
    R2Store,
    _refused,
    block_retries,
    ceiling,
    check,
    claim_full_build,
    config,
    cycle_start,
    full_build,
    override,
    record,
    refusable,
    retry_blocked,
)
from ingestion.common.budget_parts.stop import current as current
from ingestion.common.r2 import s3
from ingestion.common.report import annotate

MONTH_ATTEMPTS = 4  # tries to write a month's file: again when another job wrote it first, or storage refused

# ----------------------------------------------------------------------------- this process

_activity: list[str] = []


def start(activity: str) -> None:
    """This process runs ``activity``: its ceiling applies (graceful in the loops; hard in r2's request hook for a
    guarded activity or one with a measured ceiling, while an unguarded one without is only counted)."""
    from ingestion.common import r2

    _activity[:] = [activity]
    cfg = config()
    hard = activity in cfg["guarded"] or activity in cfg["ceilings"]
    r2.CATALOG_HARD_LIMIT = int(ceiling(activity) * float(cfg["hard_stop_factor"])) if hard else None


@contextmanager
def bookkeeping() -> Iterator[None]:
    """No hard stop inside: a build's fingerprint recording (warehouse/changed.py ``record``) finishes even past the
    ceiling. A stop there would be caught after the billed read and leave every model unrecorded, so the next build
    would rebuild them all again (a loop). The requests are still counted."""
    from ingestion.common import r2

    limit, r2.CATALOG_HARD_LIMIT = r2.CATALOG_HARD_LIMIT, None
    try:
        yield
    finally:
        r2.CATALOG_HARD_LIMIT = limit


def requests_so_far() -> dict[str, int]:
    from ingestion.common import r2

    pyiceberg, duckdb = sum(r2.CATALOG_CALLS.values()), sum(r2.DUCKDB_CATALOG_CALLS.values())
    return {"pyiceberg": pyiceberg, "duckdb": duckdb, "total": pyiceberg + duckdb}


def ceiling_reached() -> bool:
    """True once this process's activity has sent its ceiling of catalog requests: start no new work."""
    return bool(_activity) and requests_so_far()["total"] >= ceiling(_activity[0])


def guard(source: str, activity: str, store=None, now: datetime | None = None) -> bool:
    """Before an activity: start its ceiling and check the cycle budget. False (with an error annotation) when it
    must not start."""
    from ingestion.common.report import annotate

    start(activity)
    if not refusable(source, activity):
        return True
    try:
        result = check(store or R2Store(), activity, now or datetime.now(UTC), override(), source)
    except Exception as error:  # no credentials, or the state not writable: refused, as R2 is then unusable too
        result = {"allowed": override(), "reason": f"budget not checked: {type(error).__name__}: {str(error)[:200]}"}
        result["override"] = override()
    if result["allowed"]:
        if result.get("override") or result["reason"] != "ok":
            annotate("warning", f"{source} {activity} catalog budget", result)
        return True
    _refused(source, activity, result)
    return False


def full_build_slot(selector: str, models: int, store=None, now: datetime | None = None) -> bool:
    """warehouse/build.py, just before dbt runs: in the activity silver_gold.build, a full build (``full_build``)
    takes today's slot (``claim_full_build``). False, with the error annotation, when it must not run."""
    from ingestion.common.report import annotate

    activity = _activity[0] if _activity else ""
    if not full_build(activity, selector, models):
        return True
    try:
        run = os.environ.get("GITHUB_RUN_ID", "")
        result = claim_full_build(store or R2Store(), now or datetime.now(UTC), run, override(), models)
    except Exception as error:  # the state not readable or writable: refused, as R2 is then unusable too
        result = {"allowed": override(), "reason": f"budget not checked: {type(error).__name__}: {str(error)[:200]}"}
        result["override"] = override()
    if result["allowed"]:
        if result.get("override") or result["reason"] != "ok":
            annotate("warning", f"warehouse {activity} catalog budget", result)
        return True
    _refused("warehouse", activity, result)
    return False


def scheduled_build_open(store=None, now: datetime | None = None) -> bool:
    """warehouse/build.py, before the changed-only build plans: planning reads every table (about 730 requests), so
    a build that today's full-build limit would refuse is stopped here, without them."""
    if not _activity or _activity[0] != "silver_gold.build" or override():
        return True
    try:
        if not retry_blocked(store or R2Store(), now or datetime.now(UTC)):
            return True
        reason = "today's full build failed, or one was already refused (UTC day); not planned"
    except Exception as error:  # an unreadable state is no budget, as in full_build_slot
        reason = f"budget not checked: {type(error).__name__}: {str(error)[:200]}"
    _refused("warehouse", _activity[0], {"allowed": False, "reason": reason, "override": False})
    return False


def full_build_failed(models: int, store=None, now: datetime | None = None) -> None:
    """warehouse/build.py, after a changed-only build that failed: a full one is not tried again that day."""
    from ingestion.common.report import annotate

    if not _activity or not full_build(_activity[0], "", models):
        return
    try:
        block_retries(store or R2Store(), now or datetime.now(UTC))
    except Exception as error:  # the next attempt is still refused at its slot, after planning
        annotate("warning", "warehouse catalog budget", {"retry_not_blocked": f"{type(error).__name__}: {error}"[:300]})


def finish(source: str, activity: str, store: Any = None, now: datetime | None = None) -> dict | None:
    """After an activity: add its requests to the cycle's state, its receipts and repeated reads to the month's file.
    Never fails the job (a warning instead)."""
    from ingestion.common import r2

    counts = requests_so_far()
    usage: dict[str, Any] = {
        "requests": counts["total"],
        "receipts": r2.RECEIPT_READS["from_storage"],
        "reads": dict(r2.TABLE_READS),
    }
    if not usage["requests"] and not usage["receipts"] and not usage["reads"]:
        return None
    when = now or datetime.now(UTC)
    totals = _record(source, activity, counts, store, when) if usage["requests"] else None
    count_month(source, activity, usage, when)
    return totals


def _record(source: str, activity: str, counts: dict[str, int], store: Any, now: datetime) -> dict[str, Any] | None:
    """Add an activity's requests to the cycle's state; a warning, and None, when the state cannot be written."""
    try:
        totals = record(store or R2Store(), activity, counts["pyiceberg"], counts["duckdb"], now)
    except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError, OSError, ValueError) as fault:
        error = f"{type(fault).__name__}: {str(fault)[:300]}"
        annotate("warning", f"{source} {activity} catalog budget not recorded", {**counts, "error": error})
        return None
    if totals["total"] >= int(config()["refuse_at"]):
        annotate("warning", f"{source} {activity} catalog budget reached", totals)
    return totals


def count_month(source: str, activity: str, usage: dict[str, Any], now: datetime) -> None:
    """Add a step's usage to the month's file; warn if it cannot be written, or if the forecast is too high."""
    try:
        month = _update_month(source, activity, usage, now)
    except (botocore.exceptions.BotoCoreError, botocore.exceptions.ClientError, OSError, ValueError) as fault:
        error = f"{type(fault).__name__}: {str(fault)[:300]}"
        annotate("warning", "catalogue requests of the month not written", {"error": error})
        return
    forecast, goal = _forecast(month, now), int(config()["goal_per_month"])
    if forecast > goal:
        told = {"forecast": forecast, "goal": goal, "largest": _largest(month)}
        annotate("warning", "catalogue requests of the month", told)


def _month_key(now: datetime) -> str:
    """The storage address of the file of the month of ``now``."""
    return f"_control/cost/requests/{now:%Y-%m}.json"


def _update_month(source: str, activity: str, usage: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Write the usage into the month's file, again when another job wrote it first or storage refused."""
    for _ in range(MONTH_ATTEMPTS - 1):
        try:
            return _write_month(source, activity, usage, now)
        except botocore.exceptions.ClientError:
            continue
    return _write_month(source, activity, usage, now)


def _write_month(source: str, activity: str, usage: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Read the month's file, add the usage and write it back, unless another job wrote it meanwhile."""
    client = s3()
    bucket = os.environ.get("STORAGE_LAKEHOUSE_BUCKET_NAME", "bucket")
    key = _month_key(now)
    month, etag = _read_month(client, bucket, key)
    _add_requests(month, source, activity, usage, now)
    condition: dict[str, str] = {"IfMatch": etag} if etag else {}
    body = json.dumps(month, separators=(",", ":")).encode("utf-8")
    client.put_object(Bucket=bucket, Key=key, Body=body, **condition)
    return month


def _read_month(client: Any, bucket: str, key: str) -> tuple[dict[str, Any], str | None]:
    """The month's file and its ETag; an empty month and no ETag when the file does not exist yet."""
    try:
        reply = client.get_object(Bucket=bucket, Key=key)
    except botocore.exceptions.ClientError as fault:
        if fault.response.get("Error", {}).get("Code") != "NoSuchKey":
            raise
        return {"by_cause": {}, "by_day": {}}, None
    month = json.loads(reply["Body"].read())
    if not isinstance(month, dict):
        raise ValueError(f"{key} is not a JSON object")
    return month, str(reply["ETag"])


def _add_requests(month: dict[str, Any], source: str, activity: str, usage: dict[str, Any], now: datetime) -> None:
    """Add the step's requests, receipts and repeated reads to the month."""
    if usage["requests"]:
        _bump(month.setdefault("by_cause", {}), [source, activity], usage["requests"])
        _bump(month.setdefault("by_day", {}), [f"{now:%Y-%m-%d}", source, activity], usage["requests"])
    if usage["receipts"]:
        _bump(month.setdefault("receipts", {}), [source, activity], usage["receipts"])
    _keep_repeated(month.setdefault("read_twice", {}), source, activity, usage["reads"])


def _keep_repeated(kept: dict[str, Any], source: str, activity: str, reads: dict[str, int]) -> None:
    """Keep, per table read more than once, the largest number of reads of one run: a repeat changes nothing."""
    for table, times in reads.items():
        if times > 1:
            steps = kept.setdefault(source, {}).setdefault(activity, {})
            steps[table] = max(steps.get(table, 0), times)


def _bump(table: dict[str, Any], path: list[str], count: int) -> None:
    """Add ``count`` under the keys of ``path`` in ``table``, making the levels that are missing."""
    for key in path[:-1]:
        table = table.setdefault(key, {})
    table[path[-1]] = table.get(path[-1], 0) + count


def _forecast(month: dict[str, Any], now: datetime) -> int:
    """The month's requests so far, scaled from the day of the month to all days of the month."""
    total = sum(n for steps in month["by_cause"].values() for n in steps.values())
    return total * calendar.monthrange(now.year, now.month)[1] // now.day


def _largest(month: dict[str, Any]) -> list[str]:
    """The three largest causes of the month, as ``source activity requests`` with the thousands grouped."""
    causes = [
        (total, source, activity) for source, steps in month["by_cause"].items() for activity, total in steps.items()
    ]
    causes.sort(reverse=True)
    return [f"{source} {activity} {total:,}" for total, source, activity in causes[:3]]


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
    except SystemExit as stop:  # as Python itself: an int is the exit code, anything else is printed, exit 1
        if stop.code is None or isinstance(stop.code, int):
            code = stop.code or 0
        else:
            print(stop.code, file=sys.stderr, flush=True)
            code = 1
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
    many = int(config()["full_build_models"])
    expect("full build: changed-only plan of many models", full_build("silver_gold.build", " ", many))
    expect("not a full build: changed-only plan of few models", not full_build("silver_gold.build", "", many - 1))
    expect("not a full build: changed-only plan of no model", not full_build("silver_gold.build", ""))
    expect("full build: fqn:*", full_build("silver_gold.build", "fqn:*"))
    expect("not a full build: a selector", not full_build("silver_gold.build", "silver.nbp+", many))
    expect("not a full build: another activity", not full_build("gold.publish", "", many))

    store = MemoryStore()
    now = _at("2026-12-17T09:41")
    expect("unguarded activity reads nothing", check(MemoryStore(fail_reads=True), "landing.extract", now)["allowed"])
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
    expect("downloading runs past refuse_at", check(store, "landing.extract", now)["allowed"])
    expect("loading is refused at refuse_at", not check(store, "bronze.load", now)["allowed"])
    expect("one source's loading", not check(store, "landing.extract", now, source="ms_krs")["allowed"])

    # a new cycle starts from zero and keeps the last total
    later = _at("2027-01-16T00:05")
    expect("new cycle is allowed", check(store, "gold.observations", later)["allowed"])
    record(store, "gold.publish", 5, 0, later)
    state, _ = store.read()
    expect(
        "new cycle resets the total",
        state["cycle_start"] == "2027-01-16" and state["total"] == 5 and state["previous_cycle"]["total"] >= refuse_at,
    )

    # with a limit of one full shared build a day: claimed just before dbt runs; the override lifts it; a guarded
    # check takes no slot
    limit = config()["full_builds_per_day"]
    config()["full_builds_per_day"] = 1
    store = MemoryStore()
    day = _at("2026-12-17T09:41")
    expect("the build's start check takes no slot", check(store, "silver_gold.build", day)["allowed"])
    first = claim_full_build(store, day, run="1", models=many)
    second = claim_full_build(store, _at("2026-12-17T21:00"), run="2", models=many)
    lifted = claim_full_build(store, _at("2026-12-17T22:00"), run="4", lifted=True, models=many)
    next_day = claim_full_build(store, _at("2026-12-18T00:10"), run="5", models=many)
    expect("first full build of the day runs", first["allowed"])
    expect("second full build of the day is refused", not second["allowed"])
    expect("override lifts the daily limit", lifted["allowed"])
    expect("next day's full build runs", next_day["allowed"])
    state, _ = store.read()
    expect("only claimed full builds are counted", [b["run"] for b in state["full_builds"]] == ["1", "4", "5"])
    # a concurrent claim between this build's read and write: only one of the two gets the day's slot
    store = MemoryStore()
    store.interleave = lambda: claim_full_build(store, day, run="a", models=many)
    expect("concurrent claims: one slot", not claim_full_build(store, day, run="b", models=many)["allowed"])

    # full_build_slot (warehouse/build.py, just before dbt): only in silver_gold.build and for a full build
    saved = list(_activity)
    try:
        store = MemoryStore()
        _activity[:] = ["silver_gold.build"]
        small = full_build_slot("", many - 1, store, day)
        expect("a small changed-only build takes no slot", small and store.read() == (None, None))
        expect("a full changed-only build takes the slot", full_build_slot("", many, store, day))
        expect("a second full build that day is refused", not _quiet(full_build_slot, "fqn:*", 0, store, day))
        expect("after a refusal the next build is not planned", not _quiet(scheduled_build_open, store, day))
        expect("the next day plans again", scheduled_build_open(store, _at("2026-12-18T00:10")))
        failed = MemoryStore()
        full_build_failed(many - 1, failed, day)
        expect("a failed small build blocks nothing", scheduled_build_open(failed, day))
        claim_full_build(failed, day, run="1", models=many)
        full_build_failed(many, failed, day)
        expect("a failed full build is not planned again", not _quiet(scheduled_build_open, failed, day))
        config()["full_builds_per_day"] = 2
        two = MemoryStore()
        for run in ("1", "2"):
            expect(f"build {run} of two a day runs", claim_full_build(two, day, run=run, models=many)["allowed"])
            full_build_failed(many, two, day)
            open_now = scheduled_build_open(two, day) if run == "1" else _quiet(scheduled_build_open, two, day)
            expect(f"after failed build {run} of two", open_now == (run == "1"))
        _activity[:] = ["dev"]
        expect("a Dev build takes no slot", full_build_slot("fqn:*", 0, MemoryStore(fail_reads=True), day))
    finally:
        _activity[:] = saved
        config()["full_builds_per_day"] = limit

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
    problems += _process_cases()
    return problems


def _quiet(func, *args):
    """``func(*args)`` without its annotations on stdout (a refusal annotates)."""
    import contextlib
    import io

    with contextlib.redirect_stdout(io.StringIO()):
        return func(*args)


def _process_cases() -> list[str]:
    """The hard stop (guarded and measured activities only; lifted in bookkeeping), run_module's SystemExit, and
    the DuckDB HTTP log read from another process's files."""
    import contextlib
    import io
    import types

    from ingestion.common import r2

    problems: list[str] = []

    def expect(name: str, ok: bool) -> None:
        if not ok:
            problems.append(f"catalog_budget: {name}")

    saved = (list(_activity), r2.CATALOG_HARD_LIMIT, dict(r2.CATALOG_CALLS), dict(r2.DUCKDB_CATALOG_CALLS))
    try:
        start("bronze.load")
        expect("an unguarded activity without a measured ceiling is only counted", r2.CATALOG_HARD_LIMIT is None)
        start("silver_gold.build")
        expect("a guarded activity has a hard stop", int(ceiling("silver_gold.build") * 1.2) == r2.CATALOG_HARD_LIMIT)
        r2.CATALOG_CALLS.clear()
        r2.CATALOG_CALLS["load_table"] = r2.CATALOG_HARD_LIMIT + 1
        request = types.SimpleNamespace(method="GET", url="https://cat.example/v1/a/namespaces/n/tables/t")
        response = types.SimpleNamespace(request=request)
        try:
            r2._count_catalog_response(response)
            expect("a read past the hard stop raises", False)
        except r2.CatalogCeilingExceeded:
            pass
        try:
            with bookkeeping():
                r2._count_catalog_response(response)
            expect("bookkeeping restores the hard stop", r2.CATALOG_HARD_LIMIT is not None)
        except r2.CatalogCeilingExceeded:
            expect("no hard stop while a build records its fingerprints (bookkeeping)", False)
    finally:
        _activity[:], r2.CATALOG_HARD_LIMIT = saved[0], saved[1]
        r2.CATALOG_CALLS.clear()
        r2.CATALOG_CALLS.update(saved[2])
        r2.DUCKDB_CATALOG_CALLS.clear()
        r2.DUCKDB_CATALOG_CALLS.update(saved[3])

    # run_module keeps a SystemExit's code, and prints a message as Python would (ops/gold_keys.py exits so)
    with tempfile.TemporaryDirectory() as folder:
        scripts = {"zz_exit_text": "raise SystemExit('no such block')", "zz_exit_four": "raise SystemExit(4)"}
        for name, body in scripts.items():
            Path(folder, f"{name}.py").write_text(body + "\n")
        sys.path.insert(0, folder)
        argv, err = list(sys.argv), io.StringIO()
        r2.CATALOG_CALLS.clear()  # no requests: nothing to annotate or record
        r2.DUCKDB_CATALOG_CALLS.clear()
        try:
            with contextlib.redirect_stderr(err):
                text, four = run_module("ops.zz", "zz_exit_text", []), run_module("ops.zz", "zz_exit_four", [])
        finally:
            sys.path.remove(folder)
            sys.argv[:] = argv
            _activity[:], r2.CATALOG_HARD_LIMIT = saved[0], saved[1]
            r2.CATALOG_CALLS.update(saved[2])
            r2.DUCKDB_CATALOG_CALLS.update(saved[3])
    expect("run_module: a SystemExit message is printed, exit 1", text == 1 and "no such block" in err.getvalue())
    expect("run_module: a SystemExit code is kept", four == 4)

    # DuckDB's HTTP log in files: what one process logged, another reads (dbt, then warehouse/build.py)
    import duckdb

    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder, "http")
        con = duckdb.connect(":memory:")
        enable_http_logging(con, log)
        for method, url in [("GET", "https://cat.example/acc/b/v1/config?w=1"), ("GET", "https://files.example/x")]:
            entry = f"{{'request': {{'type': {method}, 'url': '{url}', 'headers': {{}}}}, 'response': {{}}}}"
            con.execute("select write_log(?, log_type := 'HTTP', level := 'info')", [entry])
        con.close()
        got = logged_requests(log, "https://cat.example/acc/b")
        expect(f"the HTTP log is read from its files, catalog host only {got}", got == {"config": 1})
        expect("no log folder: nothing", logged_requests(Path(folder, "none"), "https://cat.example") == {})
    return problems


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "run":
        sys.exit(run_module(sys.argv[2], sys.argv[3], sys.argv[4:]))
    raise SystemExit("usage: python -m ingestion.common.catalog_budget run <activity> <module> [args...]")
