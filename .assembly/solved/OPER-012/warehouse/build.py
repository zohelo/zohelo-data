"""silver_gold.build: dbt build of the warehouse SQL project against the R2 Data Catalog.

The run filter becomes dbt's --select (e.g. "silver.nbp" or "nbp_fx_rates+"). An empty
filter (the scheduled run) builds only the models whose inputs or code changed since their
last build (warehouse/changed.py, owner policy #822), incremental models incrementally unless
their code changed; "fqn:*" builds everything (the per-block incremental Gold models in full, #3204 PR B). Eurostat and
GUS BDL observations are not dbt models: their loaders write Silver per entity (design #875,
warehouse/entity/). A build whose failed models all failed on transient catalog errors (the rate limit, HTTP
429, or an Iceberg commit that does not yet see a table the build just created, #2574) is
resumed with `dbt retry` after declared waits, with fewer threads, and after them again while each retry
re-runs fewer nodes, up to a retry count and a deadline (#2618); failing data tests do not prevent that (#2789). No
retry re-runs more than `retry_max_nodes` failed and skipped nodes, and none is sent once the activity reached its
R2 Data Catalog ceiling (#3695).
Target prod writes to the silver/gold namespaces; results (models, tests, failures) are
published per build as an annotation (GitHub keeps the first 10 per step) and in the step
summary (all builds).
"""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import subprocess
import time
from typing import Any

import yaml

from ingestion.common.report import ANNOTATION_LIMIT, annotate, step_summary
from warehouse import declared
from warehouse.build_parts import late_tables, places, times

PROJECT = Path(__file__).resolve().parent
_RETRY = yaml.safe_load((PROJECT / "warehouse.yaml").read_text())
RATE_LIMIT_WAITS = [float(s) for s in _RETRY["rate_limit_retry_waits"]]
RATE_LIMIT_THREADS = int(_RETRY["rate_limit_retry_threads"])
# After the declared waits, retries go on with the last wait while each one re-runs fewer nodes than the one
# before (the catalog still answers 429, but the build advances), up to this many retries in all and only while
# the next wait ends before the deadline, counted from the process start (job limit 180 min).
RATE_LIMIT_MAX_RETRIES = int(_RETRY["rate_limit_retry_max"])
RATE_LIMIT_DEADLINE_S = 60.0 * float(_RETRY["rate_limit_retry_deadline_minutes"])
_PROCESS_START = time.time()  # the deadline counts from here: planning and the build both run in the job's limit
COMMIT_RETRY_THREADS = int(_RETRY["commit_retry_threads"])
# Owner policy #822: only small tables are rebuilt in full; each full-rebuild model has a row ceiling.
FULL_REBUILD = declared.full_rebuild()  # warehouse.yaml and each source's own YAML
# Topics settings (docs/topics.md): weights, windows and thresholds, passed to every build as the dbt var `topics`.
TOPICS = _RETRY["topics"]


def main(select: str = "", target: str = "prod", variables: dict | None = None) -> int:
    try:
        return _main(select, target, variables)
    except Exception:
        import traceback

        annotate("error", "warehouse build crashed", {"traceback": traceback.format_exc()[-3000:]})
        raise


def _main(select: str, target: str, variables: dict | None) -> int:
    places.before_plan()
    selectors = [s.strip() for s in select.replace(",", " ").split() if s.strip()]
    if not selectors and target == "prod":
        return changed_only(target, variables)
    from ingestion.common import catalog_budget

    # `fqn:*` takes the day's full-build slot just before dbt runs (#3695); a refusal is exit 3, as at the start
    if not catalog_budget.full_build_slot(" ".join(selectors), 0):
        return 3
    return build_once(selectors, target, variables)[0]


def changed_only(target: str, variables: dict | None) -> int:
    """The scheduled build: only models whose inputs or code changed (warehouse/changed.py)."""
    from ingestion.common import catalog_budget
    from ingestion.common.r2 import catalog
    from warehouse import changed

    if not catalog_budget.scheduled_build_open():  # before the plan reads every table
        return 3
    cat = catalog()
    meta = changed.manifest(target)
    plan = changed.plan(cat, meta)
    step_summary(f"## warehouse · changed models\n\n```json\n{json.dumps(plan, indent=2)}\n```\n")
    if plan["stalled"]:
        # A waiting model that has a table is not a new source: it would stay frozen, and a stalled Gold block
        # passed on as empty would take its rows out of the facts. Nothing is built or published.
        annotate("error", "warehouse dbt build: stalled models, nothing built", _stalled(plan["stalled"]))
        return 1
    if not plan["select"]:
        places.end({})
        # Descriptions, tests and metrics can change without a rebuild; the parse's manifest is current.
        summary = {"target": target, "changed_only": {"rebuilt": 0, **_why(plan)}}
        annotate("notice", "warehouse dbt build", summary)
        return 0
    # A plan of many models (a shared-code change rebuilds them all) takes the day's full-build slot, just before dbt
    # runs (#3695): a small plan, or a run that stopped above, takes none.
    if not catalog_budget.full_build_slot("", len(plan["select"])):
        return 3
    variables = dict(variables or {})
    if plan["full_refresh"]:
        variables["full_refresh_models"] = plan["full_refresh"]
    # Always set in the changed-only build, also when empty: without it a per-block model rebuilds in full
    # (macros/poc_incremental.sql poc_block_full_refresh).
    variables["changed_blocks"] = plan["changed_blocks"]
    if plan["empty_blocks"]:  # the only Gold blocks poc_observations() may find without a table
        variables["waiting_blocks"] = plan["empty_blocks"]
    if plan["waiting"]:  # the only optional inputs poc_optional_ref() may find without a table
        variables["waiting_models"] = plan["waiting"]
    # dbt would run a test that joins a waiting model to a rebuilt one, against a table that does not exist (#2948)
    code = build_once(
        plan["select"],
        target,
        variables,
        changed_plan={"cat": cat, "meta": meta, **plan},
        exclude=plan["waiting_tests"],
    )[0]
    if code:
        catalog_budget.full_build_failed(len(plan["select"]))
    return code


STALLED_SHOWN = 20  # models named in the annotation; the step summary has the whole plan


def _stalled(stalled: dict[str, list[str]]) -> dict:
    """The stalled models for the error annotation: what happened, what to do, and each model with the source
    tables it waits for (the first STALLED_SHOWN, with a count of the rest)."""
    shown = dict(list(stalled.items())[:STALLED_SHOWN])
    out = {
        "error": (
            "models that have a table in production are waiting for source tables that do not exist; they would "
            "not be rebuilt, and a Gold block among them must never be read as empty. Nothing was built."
        ),
        "fix": (
            "load the missing source tables (the source's first Bronze run), or make the new input optional "
            "(poc_optional_ref and config meta optional_parents), or take it out of the model"
        ),
        "stalled": shown,
    }
    if len(stalled) > len(shown):
        out["stalled_more"] = len(stalled) - len(shown)
    return out


def _why(plan: dict) -> dict:
    """Counts of the rebuild reasons by kind, and of unchanged models (fits any annotation)."""
    kinds: dict[str, int] = {}
    for reason in plan["reasons"].values():
        kind = reason.split(":")[0]
        kinds[kind] = kinds.get(kind, 0) + 1
    return {
        "unchanged": plan["unchanged"],
        "why": kinds,
        "waiting": plan.get("waiting", []),
        "empty_blocks": plan.get("empty_blocks", []),  # waiting Gold blocks the facts read as zero rows
        # Gold blocks the per-block incremental models replace (#3204 PR B); the step summary has the names
        "changed_blocks": len(plan.get("changed_blocks", [])),
    }


MAX_FAILURES_SHOWN = 8
ANNOTATION_FIT = ANNOTATION_LIMIT - 100  # room for the title


def _short(message: str, head: int = 200, tail: int = 600) -> str:
    """A failure message cut to fit an annotation, keeping its end: errors such as Iceberg
    commit failures put a long catalog URL first and the HTTP status and reason last."""
    return message if len(message) <= head + tail else f"{message[:head]} ... {message[-tail:]}"


SELECT_SHOWN_CHARS = 400  # of the select list in the annotation; the rest is a count


def _select_for_annotation(selectors: list[str], limit: int = SELECT_SHOWN_CHARS) -> dict:
    """The select list for the annotation: whole when short, else its first names and `select_count`.

    A changed-only build after a shared macro or seed change selects 150 to 200 models, about 4,000 characters:
    left whole, the annotation was cut inside the list and lost exit_code, row_ceilings and every failure (#2875)."""
    if len(json.dumps(selectors, separators=(",", ":"))) <= limit:
        return {"select": selectors}
    first: list[str] = []
    for name in selectors:
        if len(json.dumps([*first, name], separators=(",", ":"))) > limit:
            break
        first.append(name)
    return {"select": first, "select_count": len(selectors), "select_more": len(selectors) - len(first)}


def _for_annotation(summary: dict, shown: int = MAX_FAILURES_SHOWN) -> dict:
    """The summary fitted to one annotation: a long select list is shortened to its first names and a
    count; failures go last, at most `shown` of them (fewer if escaping makes them too long) with a
    count of the rest, their messages sharing 2,400 characters, so the batch and catalog results are
    never cut off. The step summary keeps the select list and every failure in full."""
    failures = summary["failures"]
    out = {k: v for k, v in summary.items() if k != "failures"}
    out.update(_select_for_annotation(summary.get("select") or []))
    budget = 2400 // max(1, min(len(failures), shown))
    listed = [
        {**f, "message": _short(f["message"], head=min(200, budget // 4), tail=max(1, min(600, budget * 3 // 4)))}
        for f in failures[:shown]
    ]
    # JSON escaping (quotes, newlines, non-ASCII) can still push it over: drop failures from
    # the end until the escaped text fits, counting them in failures_more.
    while True:
        if len(failures) > len(listed):
            out["failures_more"] = len(failures) - len(listed)
        out["failures"] = listed
        if not listed or len(json.dumps(out, default=str, separators=(",", ":"))) <= ANNOTATION_FIT:
            return out
        listed = listed[:-1]


RESULTS = PROJECT / "target" / "run_results.json"
# DuckDB's HTTP log of one dbt command (#3695): the plugin warehouse/dbt_http_log.py writes it to files in this folder
# from before the ATTACH; after the command its requests to the R2 Data Catalog are read from there and counted.
HTTP_LOG = PROJECT / "target" / "duckdb_http_log"


def _dbt(command: list[str]) -> tuple[int, list[dict], str]:
    """Run one dbt command; returns its exit code, the results it wrote and its output tail.
    `dbt retry` reads the previous run_results.json, so only results newer than the start count.
    DuckDB's catalog requests of the command are added to r2.DUCKDB_CATALOG_CALLS."""
    import shutil

    from ingestion.common import catalog_budget, r2
    from warehouse import changed

    started = time.time()
    shutil.rmtree(HTTP_LOG, ignore_errors=True)
    env = {**changed.dbt_env(), catalog_budget.HTTP_LOG_ENV: str(HTTP_LOG)}
    completed = subprocess.run(command, cwd=PROJECT, env=env, text=True, capture_output=True)
    print(completed.stdout[-20000:], completed.stderr[-5000:], sep="\n", flush=True)
    results = []
    if RESULTS.exists() and RESULTS.stat().st_mtime >= started:
        results = json.loads(RESULTS.read_text()).get("results", [])
    try:
        requests = catalog_budget.logged_requests(HTTP_LOG)
    except Exception as error:  # an unreadable log is reported below as no count, never fails the build
        requests = {}
        print(f"DuckDB HTTP log not read: {type(error).__name__}: {str(error)[:300]}", flush=True)
    shutil.rmtree(HTTP_LOG, ignore_errors=True)
    r2.add_catalog_calls(requests, duckdb=True)
    _zero_requests(command, results, requests)
    return completed.returncode, results, completed.stdout[-1500:]


FAILED = ("error", "fail", "runtime error")


RATE_LIMITED = "HTTP 429"
# An Iceberg commit right after a table's creation can miss it in the R2 Data Catalog ("Failed to
# commit Iceberg transaction: Table nbp_fx_rates__dbt_tmp does not exist", #2574); a rerun of the
# model drops the leftover __dbt_tmp/__dbt_backup and succeeds.
COMMIT_FAILED = "Failed to commit Iceberg transaction"


def _zero_requests(command: list[str], results: list[dict], requests: dict[str, int]) -> dict | None:
    """A warning when a dbt command ran at least one node but DuckDB's HTTP log shows no catalog request (#3695): an
    ATTACH always sends at least /v1/config, so the count failed (no log, the plugin not loaded, the iceberg
    extension's requests not logged) and the budget is missing DuckDB's share. The build goes on (fail-open,
    visible)."""
    ran = sum(1 for r in results if r.get("status") != "skipped")
    if ran == 0 or sum(requests.values()) > 0:
        return None
    out = {
        "command": " ".join(command[:2]),
        "nodes_run": ran,
        "duckdb_catalog_requests": 0,
        "meaning": "DuckDB's catalog requests were not counted; the cycle's budget is a floor without them",
        "check": "warehouse/dbt_http_log.py (profiles.yml plugins) and its log folder warehouse/target/duckdb_http_log",
    }
    annotate("warning", "warehouse dbt: no DuckDB catalog requests counted", out)
    return out


def _transient(message: str) -> bool:
    return RATE_LIMITED in message or COMMIT_FAILED in message


def _transient_only(results: list[dict]) -> bool:
    """True when some failure is transient (the catalog's HTTP 429 rate limit or an Iceberg
    commit failure) and every failed model, seed or snapshot failed transiently. A data test
    that finds rows (#2789) does not block the retry: `dbt retry` re-runs it, it fails again,
    and the build still fails on it, but the rate-limited models get built."""
    failures = [r for r in results if r["status"] in FAILED]
    blocking = [r for r in failures if not r["unique_id"].startswith("test.") and not _transient(str(r.get("message")))]
    return any(_transient(str(r.get("message"))) for r in failures) and not blocking


def _retry_threads(results: list[dict]) -> int:
    """Threads of a retry: one after a commit failure (no concurrent commits), else fewer than the build's."""
    commit = any(r["status"] in FAILED and COMMIT_FAILED in str(r.get("message")) for r in results)
    return COMMIT_RETRY_THREADS if commit else RATE_LIMIT_THREADS


RETRY_MAX_NODES = int(_RETRY["retry_max_nodes"])


def _rerun_nodes(results: list[dict]) -> int:
    """The nodes `dbt retry` would run again: the failed and the skipped ones."""
    return sum(1 for r in results if r["status"] in FAILED or r["status"] == "skipped")


def _retry_stop(results: list[dict]) -> dict | None:
    """Why no `dbt retry` is sent (#3695), or None: too many nodes to run again (one failing test before a shared
    model skipped about 240 nodes, each retry re-ran them all), or the activity's catalog ceiling reached. The node
    limit applies when a data test failed: without one, the skipped nodes wait only for a transient failure, and
    building them now costs less than building them in another run."""
    from ingestion.common import catalog_budget

    nodes = _rerun_nodes(results)
    tests_failed = any(r["status"] in FAILED and r["unique_id"].startswith("test.") for r in results)
    if nodes > RETRY_MAX_NODES and tests_failed:
        return {"reason": "too many nodes to run again", "nodes": nodes, "retry_max_nodes": RETRY_MAX_NODES}
    if catalog_budget.ceiling_reached():
        return {"reason": "catalog ceiling reached", **catalog_budget.requests_so_far()}
    return None


def _next_wait(retries: list[dict], elapsed_s: float) -> float | None:
    """The wait before the next `dbt retry`, or None to stop. The declared waits first; then the last wait again
    while the previous retry re-ran fewer nodes than the one before it (#2618: a build of 270 models still had 15
    rate-limited models after the three declared retries, each retry smaller than the last), up to
    RATE_LIMIT_MAX_RETRIES retries and only when the wait ends before RATE_LIMIT_DEADLINE_S from the process start."""
    done = len(retries)
    if done >= RATE_LIMIT_MAX_RETRIES:
        return None
    if done < len(RATE_LIMIT_WAITS):
        wait = RATE_LIMIT_WAITS[done]
    elif done >= 2 and retries[-1]["nodes"] < retries[-2]["nodes"]:
        wait = RATE_LIMIT_WAITS[-1]
    else:
        return None
    if elapsed_s + wait >= RATE_LIMIT_DEADLINE_S:
        return None
    return wait


TABLE_TYPES = ("model", "seed", "snapshot")  # the dbt nodes that write a table


def _manifest_nodes() -> dict[str, Any]:
    """The nodes of dbt's manifest of this build; empty when it was not written."""
    manifest: dict[str, Any] = {}
    manifest_path = PROJECT / "target" / "manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as fault:
            print(f"[warning] manifest not read: {fault}")
    return manifest.get("nodes", {})


def _table_of(node: dict[str, Any]) -> str:
    """The table a node writes, as schema.name, the way the end results name it."""
    return f"{node.get('schema')}.{node.get('alias') or node.get('name')}"


def _parents(node: dict[str, Any]) -> list[str]:
    """The ids of the nodes a node depends on in dbt's manifest; empty when it names none."""
    return list((node.get("depends_on") or {}).get("nodes") or [])


def _made_from(nodes: dict[str, Any]) -> dict[str, list[str]]:
    """Each table of the manifest with the tables it reads directly."""
    out: dict[str, list[str]] = {}
    for node in nodes.values():
        if node.get("resource_type") not in TABLE_TYPES:
            continue
        parents = [nodes[p] for p in _parents(node) if p in nodes]
        out[_table_of(node)] = [_table_of(p) for p in parents if p.get("resource_type") in TABLE_TYPES]
    return out


def _failed_tables(results: list[dict], nodes: dict[str, Any]) -> set[str]:
    """The tables that failed, and the tables a failed data test reads."""
    out: set[str] = set()
    for r in results:
        node = nodes.get(r["unique_id"])
        if r["status"] not in FAILED or node is None:
            continue
        if node.get("resource_type") in TABLE_TYPES:
            out.add(_table_of(node))
        elif node.get("resource_type") == "test":
            out |= {_table_of(nodes[p]) for p in _parents(node) if p in nodes}
    return out


def _built_tables(results: list[dict], nodes: dict[str, Any]) -> set[str]:
    """The tables this build wrote."""
    out: set[str] = set()
    for r in results:
        node = nodes.get(r["unique_id"])
        if r["status"] == "success" and node is not None and node.get("resource_type") in TABLE_TYPES:
            out.add(_table_of(node))
    return out


def _late_tables(
    results: list[dict], returncode: int, target: str, summary: dict[str, Any]
) -> tuple[dict[str, Any], int]:
    """Keeps the list of late tables (OPER-031) after a prod build. A failed table that stops no shared list
    lets the build end good with a warning; returns the manifest's nodes and the exit code."""
    nodes = _manifest_nodes()
    if target != "prod":
        return nodes, returncode
    failed = _failed_tables(results, nodes)
    built = _built_tables(results, nodes)
    old = late_tables.read()
    new = late_tables.late(sorted(failed), _made_from(nodes))
    today = date.today().isoformat()
    kept = {table: entry for table, entry in old.items() if table not in built and table not in new}
    for table, reason in new.items():
        kept[table] = {"reason": reason, "since": old.get(table, {}).get("since", today)}
    late_tables.write(kept)
    if not new:
        return nodes, returncode
    summary["late_tables"] = sorted(new)
    if returncode and failed and not late_tables.stops(sorted(failed)):
        summary["exit_code"] = 0
        return nodes, 0
    return nodes, returncode


def _table_seconds(ran: list[dict[str, Any]], nodes: dict[str, Any]) -> dict[str, float]:
    """The seconds dbt spent on each table, all its tries together; tests and skipped nodes are left out."""
    out: dict[str, float] = {}
    for r in ran:
        node = nodes.get(r["unique_id"])
        seconds = r.get("execution_time")
        if not r["unique_id"].startswith(("model.", "seed.", "snapshot.")) or node is None:
            continue
        if r["status"] == "skipped" or not isinstance(seconds, (int, float)):
            continue
        table = _table_of(node)
        out[table] = out.get(table, 0.0) + float(seconds)
    return out


def _record_times(ran: list[dict[str, Any]], nodes: dict[str, Any], started_ms: int, selectors: list[str]) -> None:
    """Keeps the time of this build and of each table it ran (OPER-012); a full build is the one of fqn:*."""
    seconds = time.time() - started_ms / 1000
    times.keep(_table_seconds(ran, nodes), seconds, "fqn:*" in selectors)


def build_once(
    selectors: list[str],
    target: str,
    variables: dict | None,
    changed_plan: dict | None = None,
    exclude: list[str] | None = None,
) -> tuple[int, int]:
    """One dbt build; returns (exit code, 0). With a changed-only plan, a successful build
    records its build properties on the models it wrote. ``exclude``: node names dbt leaves out (the tests of
    waiting models); `dbt retry` keeps the arguments of the build it retries."""
    started_ms = int(time.time() * 1000)
    command = ["dbt", "build", "--target", target, "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)]
    if selectors:
        command += ["--select", *selectors]
    if exclude:
        command += ["--exclude", *exclude]
    variables = {"topics": TOPICS, **(variables or {})}
    command += ["--vars", json.dumps(variables)]
    returncode, results, tail = _dbt(command)
    ran = list(results)
    # `dbt retry` re-runs the failed and skipped nodes of the previous invocation with its
    # arguments and writes results for those nodes only; they replace the earlier ones.
    latest = {r["unique_id"]: r for r in results}
    retries = []
    retry_stopped = None
    while returncode != 0 and _transient_only(list(latest.values())):
        retry_stopped = _retry_stop(list(latest.values()))
        if retry_stopped is not None:
            break
        wait = _next_wait(retries, time.time() - _PROCESS_START)
        if wait is None:
            break
        threads = _retry_threads(list(latest.values()))
        time.sleep(wait)
        retry = ["dbt", "retry", "--target", target, "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)]
        returncode, retried, tail = _dbt([*retry, "--threads", str(threads)])
        retries.append({"after_seconds": wait, "threads": threads, "nodes": len(retried), "exit_code": returncode})
        if not retried:
            retries[-1]["output_tail"] = tail[-600:]  # why it wrote no results (job logs are unreadable)
            break
        latest.update({r["unique_id"]: r for r in retried})
        ran.extend(retried)
    results = list(latest.values())
    # The exit code so far is the last dbt command's: a retry re-runs only the failed and skipped nodes, so it can
    # exit 0 while an earlier failure stays in `latest` (or write no results at all); any failure left fails the build.
    if returncode == 0 and any(r["status"] in FAILED for r in results):
        returncode = 1
    summary = {
        "target": target,
        "select": selectors,
        "exit_code": returncode,
        "by_status": {},
        "failures": [],
    }
    if retries:
        summary["transient_retries"] = retries
    if retry_stopped:
        summary["retry_stopped"] = retry_stopped
    for r in results:
        summary["by_status"][r["status"]] = summary["by_status"].get(r["status"], 0) + 1
        if r["status"] in FAILED:
            summary["failures"].append({"node": r["unique_id"], "message": str(r.get("message"))})
        elif r["status"] == "warn":  # warn-severity tests: the count of the rows they found
            summary.setdefault("warnings", []).append({"node": r["unique_id"], "rows": r.get("failures")})
    if not results:
        summary["output_tail"] = tail
    if changed_plan is not None:
        from warehouse import changed

        summary["changed_only"] = {
            "rebuilt": len(selectors),
            "full_refresh": changed_plan["full_refresh"],
            **_why(changed_plan),
        }
        if changed_plan.get("waiting_tests"):
            # The proof that none of them ran: a test listed under "ran" was not matched by --exclude.
            held = changed.waiting_tests(changed_plan["meta"], changed_plan["waiting"])
            ran = sorted(held[r["unique_id"]] for r in results if r["unique_id"] in held)
            summary["changed_only"]["waiting_tests"] = {"left_out": len(held), "ran": ran}
        from ingestion.common import catalog_budget

        # No hard stop while recording (#3695): a stop there would leave the built models unrecorded, so the next
        # build would rebuild them again; the requests still count.
        with catalog_budget.bookkeeping():
            summary["changed_only"]["properties"] = changed.record(
                changed_plan["cat"], changed_plan["meta"], results, started_ms, changed_plan["full_refresh"]
            )
    nodes, returncode = _late_tables(results, returncode, target, summary)
    _record_times(ran, nodes, started_ms, selectors)
    if target == "prod" and any(r["unique_id"].startswith("model.") and r["status"] == "success" for r in results):
        try:
            summary["row_ceilings"] = row_ceilings(results)
        except Exception as exc:  # the check never hides the build's own result
            summary["row_ceilings"] = {"above_twice": [], "errors": [f"{type(exc).__name__}: {str(exc)[:200]}"]}
        if summary["row_ceilings"]["above_twice"] and returncode == 0:
            returncode = 1
    end_results: dict[str, str] = {}
    for r in results:
        uid = r["unique_id"]
        if uid.startswith("test."):
            continue
        node = nodes.get(uid)
        if node is None:
            continue
        table_name = f"{node.get('schema')}.{node.get('alias') or node.get('name')}"
        status = r["status"]
        if status == "success":
            end_results[table_name] = "built"
        elif status in FAILED:
            end_results[table_name] = "failed"
            places.table_failed(table_name, str(r.get("message", "")))
        elif status == "skipped":
            end_results[table_name] = "skipped"
    places.end(end_results)
    level = "notice" if returncode == 0 else "error"
    ceilings = summary.get("row_ceilings") or {}
    if level == "notice" and (
        ceilings.get("over") or ceilings.get("unlisted") or ceilings.get("errors") or summary.get("late_tables")
    ):
        level = "warning"
    annotate(level, "warehouse dbt build", _for_annotation(summary))
    step_summary(f"## warehouse · dbt build\n\n```json\n{json.dumps(summary, indent=2)}\n```\n")
    return returncode, 0


def table_rows(table) -> int:
    """Rows of a table's current snapshot: its summary's total-records, or the data files'
    record counts when a writer left the totals out (no data scan; deletes not subtracted)."""
    from pyiceberg.manifest import DataFileContent

    snapshot = table.current_snapshot()
    if snapshot is None:
        return 0
    total = snapshot.summary.get("total-records") if snapshot.summary is not None else None
    if total is not None:
        return int(total)
    return sum(
        entry.data_file.record_count
        for manifest in snapshot.manifests(table.io)
        for entry in manifest.fetch_manifest_entry(table.io)
        if entry.data_file.content == DataFileContent.DATA
    )


def row_ceilings(results: list[dict]) -> dict:
    """Owner policy #822 (#868): the rows of each full-rebuild model this build wrote, against
    its declared ceiling (`full_rebuild`, warehouse/declared.py). Above the ceiling: a warning; above twice the
    ceiling: the build fails, so a full rebuild that grew is noticed and made incremental (or
    given an exception). A full-rebuild model missing from the list is reported as unlisted
    (repo_check fails on it too). dbt's manifest of this build gives materializations and tables."""
    from ingestion.common.r2 import catalog
    from warehouse import changed

    meta = json.loads((PROJECT / "target" / "manifest.json").read_text())
    cat = catalog()
    out: dict = {"checked": 0, "over": [], "above_twice": [], "unlisted": [], "errors": []}
    for r in results:
        uid = r["unique_id"]
        node = meta["nodes"].get(uid)
        if not uid.startswith("model.") or r["status"] != "success" or node is None:
            continue
        if node.get("config", {}).get("materialized") == "incremental":
            continue
        name = node["name"]
        if name not in FULL_REBUILD:
            out["unlisted"].append(name)
            continue
        try:
            rows = table_rows(cat.load_table(changed.relation(node)))
        except Exception as exc:  # reported, never hides the build's own result
            out["errors"].append(f"{name}: {type(exc).__name__}: {str(exc)[:150]}")
            continue
        out["checked"] += 1
        ceiling = declared.ceiling(FULL_REBUILD[name])  # rows, plus a declared weekly growth (#3595)
        if rows > ceiling:
            out["over"].append({"model": name, "rows": rows, "ceiling": ceiling})
        if rows > 2 * ceiling:
            out["above_twice"].append(name)
    out["errors"] = out["errors"][:5]
    return out
