"""Loads the planned blocks and replaces the old ones.

Moved here from warehouse/observations.py by FACTS-002.
Holds, unchanged: COMMIT_EVERY, COMMIT_SECONDS, BIG_ROWS, MAX_REMOVE_SHARE, MIN_REMOVABLE, SERIAL_BYTES_PER_MINUTE,
COMMIT_THREADS, GROUPS, NOT_READ, PROBE_SHARE, run.
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from datetime import UTC, datetime
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any

import pyarrow.parquet as pq
from pyiceberg.exceptions import NoSuchTableError

from ingestion.common import bronze_files as bf
from ingestion.common import catalog_budget
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse.observations_parts.blocks import (
    ENTITY,
    MAP_DIGEST,
    ensure_fact,
    gold_block,
    load_order,
    without_geography,
)
from warehouse.observations_parts.plan import (
    ASSIGNMENT_DIGEST,
    PROMOTION_DIGEST,
    export_assignment,
    export_lookups,
    export_promotion,
    model_digest,
    plan,
)
from warehouse.observations_parts.report import (
    REJECTED,
    annotate_commit_phases,
    blocks_in_gold,
    commit_phases,
    coverage,
    load_ranks,
)
from warehouse.observations_parts.settings import FACT_PARTITION, SOURCES, TABLES
from warehouse.observations_parts.work import work, worker_catalog_calls

COMMIT_EVERY = 200  # blocks

COMMIT_SECONDS = 600

BIG_ROWS = 50_000_000  # blocks with more Silver rows are built alone, with the full memory limit

MAX_REMOVE_SHARE = 0.05  # of the blocks Gold holds; at least MIN_REMOVABLE may always go

MIN_REMOVABLE = 10

# A block built alone is started only when its estimate fits the time left. Silver bytes, not rows: rows
# count empty cells, which cost little (AVIA_TF_ACA: 3,633 M Silver rows, 241 MB, built in 26 min;
# AVIA_TF_ACC: 92 MB in 13 min; Dev runs 43268232691, 43202733905). 6 MB a minute is below both.
SERIAL_BYTES_PER_MINUTE = 6_000_000

COMMIT_THREADS = 4  # tables committed side by side (the subject facts and the per-block tables before measures)

# Load order (O43). Areas of dim_geography below the country level carry a prefix; the Polish ones are
# TERC: (voivodeship and below), BDL: (podregion) and NUTS:PL (makroregion, region).
GROUPS = ("Polish regions", "countries and aggregates", "other")

NOT_READ = "group not read"  # reported apart: ordered with group 1, but no geography decided it

PROBE_SHARE = 0.1  # of the run's time budget; blocks not read in that time are ordered as group 2


def geography_keys(cat: Any, namespace: str, folder: Path) -> dict[str, str]:
    """The geography keys of the list of areas, written once for the run; {} when the list does not exist yet."""
    try:
        table = cat.load_table((namespace, "dim_geography"))
    except NoSuchTableError:
        return {}
    path = folder / "geography_keys.parquet"
    pq.write_table(table.scan(selected_fields=("geography_sk",)).to_arrow(), path)
    return {"geography_keys": str(path)}


def add_counts(total: dict[str, int], counted: dict[str, int]) -> None:
    """Adds the counts of one block to the total of the run, key by key."""
    for key, number in counted.items():
        total[key] = total.get(key, 0) + number


def run(argv=None) -> dict[str, Any]:
    """One run of the builder; returns its summary (``result`` says how it ended)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=sorted(SOURCES))
    parser.add_argument(
        "--minutes", type=float, default=50, help="time budget; unfinished blocks wait for the next run"
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="block ids or globs: the run builds and removes only these")
    parser.add_argument("--memory", default="4GB", help="DuckDB memory per worker for small blocks")
    parser.add_argument("--trial", default="", help="scratch namespace and prefix (Dev trials): writes only there")
    parser.add_argument(
        "--continue-only",
        action="store_true",
        help="build only when Gold already holds a block of the source (runs without a filter: the first load "
        "of a source is started by hand)",
    )
    args = parser.parse_args(argv)
    source = args.source
    namespace, prefix, rejected_id = "gold", "04_gold/", REJECTED
    if args.trial:
        namespace, prefix, rejected_id = args.trial, f"{args.trial}/gold/", (args.trial, REJECTED[1])
    started = time.monotonic()
    deadline = started + args.minutes * 60
    cat = bf.retry(catalog, "catalog")
    if args.continue_only and not blocks_in_gold(cat, source, namespace):
        summary = {
            "operation": f"{source}-gold-observations",
            "result": "not_started",
            "reason": "Gold holds no block of this source and the run has no filter: the first load is started "
            "by hand, Pipeline run `gold: observations` with filter `*` (every block) or block ids",
        }
        print(json.dumps(summary, sort_keys=True), flush=True)
        annotate("notice", f"{source} gold observations", summary)
        return summary
    tmp_root = os.environ.get("DUCKDB_TEMP_DIRECTORY") or tempfile.gettempdir()
    Path(tmp_root).mkdir(parents=True, exist_ok=True)
    lookup_dir = Path(tempfile.mkdtemp(prefix=f"gold-{source}-lookups-", dir=tmp_root))
    try:
        lookups, geo_map = export_lookups(cat, source, lookup_dir)
        promotion_paths, promotion = export_promotion(cat, source, lookup_dir)
        lookups.update(promotion_paths)
        assignment_paths, assignment_digest = export_assignment(source, lookup_dir)
        lookups.update(assignment_paths)
        lookups.update(geography_keys(cat, namespace, lookup_dir))
        only = {b.upper() for b in args.only} if args.only else None
        p = plan(
            cat,
            source,
            model_digest(source),
            geo_map,
            namespace,
            rejected_id,
            only,
            promotion=promotion,
            assignment={"paths": assignment_paths, "digest": assignment_digest},
        )
        ids = p["ids"]
        for table_id in ids.values():
            et.configure(table_id)
        # O43: Polish regions, then countries and aggregates, then the rest; smaller blocks first in a group
        if SOURCES[source].get("load_order"):  # the order is in the source's structure lookup: nothing is read
            ranks = load_ranks(source, lookups)
            groups = {c["block"]: min(ranks.get(c["block"], len(GROUPS) - 1), len(GROUPS) - 1) for c in p["todo"]}
            decided = set(groups)  # the last group's name says "or level unknown"
        else:
            groups, decided = load_order(
                source, p["todo"], geo_map, args.minutes * 60 * PROBE_SHARE, without_geography(source, lookups)
            )
        group_names = SOURCES[source].get("groups", GROUPS)
        todo = sorted(p["todo"], key=lambda c: (groups[c["block"]], c["rows"]))
        totals = {
            "built": 0,
            "rows": 0,
            "rows_in_facts": 0,
            "series": 0,
            "measures": 0,
            "combinations": 0,
            "bytes": 0,
            "silver_rows": 0,
        }
        rows_by_fact: dict[str, int] = {}  # rows of the built blocks per subject fact (P4)
        fact_held = {name: set(blocks) for name, blocks in p["fact_held"].items()}  # kept current by commit()
        fact_ensured: dict[str, Any] = {}
        # series of the built blocks by the age and sex match of their breakdown (P3, #3649 condition 7)
        matches_by = {"age": {}, "sex": {}}
        built: list[dict[str, Any]] = []
        built_by_group = [0, 0, 0, 0]  # the three groups, then the blocks whose group was not read
        not_loaded: dict[str, int] = {}
        left_out_now: dict[str, int] = {}  # series left out by a reason (left_out.py), of the blocks written
        rejected_now: list[dict[str, str]] = []
        excluded_now: dict[str, dict[str, Any]] = {}  # block -> its error and Silver rows with a value
        failed: list[dict[str, str]] = []
        waiting: list[str] = []
        pending: list[dict[str, Any]] = []
        slowest: list[tuple[float, str, int]] = []
        # worker seconds of the blocks built or rejected, by phase (read the inputs, run the SQL, write the four
        # files, of which waiting for throttled requests); with `commit_seconds` they show where a run's time goes
        phase_seconds: dict[str, float] = {}
        commit_seconds = 0.0
        # per table, what its commits cost by phase (et.PHASES) and the data files they added and deleted; and the
        # wall seconds of commit() by step (prepare: the subject facts loaded, created or evolved; the tables before
        # measures side by side; measures; the rejections)
        commit_tables: dict[str, dict[str, Any]] = {}
        commit_wall = {"calls": 0, "prepare": 0.0, "parallel": 0.0, "measures": 0.0, "rejections": 0.0}
        last_commit = time.monotonic()

        def count_commit(table_id: tuple[str, str], result: dict[str, Any]) -> None:
            item = commit_tables.setdefault(
                table_id[1],
                {"commits": 0, "attempts": 0, "data_files_added": 0, "data_files_deleted": 0, "manifests": None}
                | {"seconds": dict.fromkeys(et.PHASES, 0.0)},
            )
            for key in ("commits", "attempts", "data_files_added", "data_files_deleted"):
                item[key] += result[key]
            for phase, seconds in result["seconds"].items():
                item["seconds"][phase] += seconds
            if result["manifests"] is not None:
                item["manifests"] = result["manifests"]

        def commit(removed: list[str] | None = None) -> None:
            nonlocal pending, last_commit, commit_seconds
            commit_started = time.monotonic()
            bad = [r for r in pending if r["status"] in ("rejected", "excluded")]  # an exclusion is keyed alike
            ok = [r for r in pending if r["status"] == "ok"]
            # the subject facts and the tables other than measures first, side by side (COMMIT_THREADS: each commit is
            # mostly the writer's own manifest I/O, and commits to different tables never conflict); measures last, as
            # a block counts as built only when every table holds its recipe and measures (never empty) holds it only
            # after every other table was committed. A subject fact takes the blocks whose rows it gets and gives up
            # (an empty list) the blocks it held whose rows now go elsewhere or that left Silver; its partition is
            # rule:<source>:<block>.
            commits: list[tuple[tuple[str, str], str, dict[str, list[str]]]] = []
            for name in sorted({n for r in ok for n in r["fact_uris"]} | set(fact_held)):
                wanted = {r["block"]: [r["fact_uris"][name]] for r in ok if name in r["fact_uris"]}
                wanted.update(
                    {r["block"]: [] for r in ok if name not in r["fact_uris"] and r["block"] in fact_held.get(name, ())}
                )
                wanted.update({b: [] for b in removed or [] if b in fact_held.get(name, ())})
                if not wanted:
                    continue
                if name not in fact_ensured:
                    fact_ensured[name] = ensure_fact(cat, (namespace, name))
                commits.append(
                    ((namespace, name), FACT_PARTITION, {gold_block(source, b): u for b, u in wanted.items()})
                )
                fact_held[name] = (fact_held.get(name, set()) | {b for b, u in wanted.items() if u}) - {
                    b for b, u in wanted.items() if not u
                }
            last = []
            for name in TABLES:
                wanted = {r["block"]: [u for u in [r["uris"][name]] if u] for r in ok}
                wanted.update({block: [] for block in removed or []})
                if wanted:
                    (last if name == "measures" else commits).append((ids[name], ENTITY, wanted))
            operation = f"{source}-gold-observations"
            step = time.monotonic()
            commit_wall["prepare"] += step - commit_started
            with ThreadPoolExecutor(max_workers=COMMIT_THREADS) as pool:
                results = list(pool.map(lambda c: et.replace(cat, c[0], c[1], c[2], [c[1]], operation), commits))
            for (table_id, _, _), result in zip(commits, results, strict=True):
                count_commit(table_id, result)
            commit_wall["parallel"] += time.monotonic() - step
            step = time.monotonic()
            for table_id, column, wanted in last:
                count_commit(table_id, et.replace(cat, table_id, column, wanted, [column], operation))
            commit_wall["measures"] += time.monotonic() - step
            step = time.monotonic()
            bf.record_rejections(
                cat,
                rejected_id,
                [
                    {
                        "entity": f"{source}:{r['block']}",
                        "raw_sha256": f"{source}:{r['block']}:{r['recipe']}.{p['maps_digest']}",
                        "landing_key": "",
                        "error": r["error"],
                        "recorded_at": datetime.now(UTC),
                        "code_sha": os.environ.get("GITHUB_SHA", "unknown"),
                    }
                    for r in bad
                ],
            )
            commit_wall["rejections"] += time.monotonic() - step
            commit_wall["calls"] += 1
            built.extend(r for r in pending if r["status"] == "ok")  # in Gold only once committed
            pending, last_commit = [], time.monotonic()
            commit_seconds += last_commit - commit_started

        def account(result: dict[str, Any]) -> None:
            worker_catalog_calls(result)
            if result["status"] == "failed":
                failed.append({"block": result["block"], "error": result["error"][:200]})
                return
            pending.append(result)
            for phase, seconds in result.get("phases", {}).items():
                phase_seconds[phase] = phase_seconds.get(phase, 0.0) + seconds
            if result["status"] == "ok":
                totals["built"] += 1
                built_by_group[groups[result["block"]] if result["block"] in decided else len(GROUPS)] += 1
                for key in ("rows", "rows_in_facts", "series", "measures", "combinations", "bytes", "silver_rows"):
                    totals[key] += result[key]
                for name, rows in result.get("fact_rows", {}).items():
                    rows_by_fact[name] = rows_by_fact.get(name, 0) + rows
                for dimension, counted in matches_by.items():
                    for match, series in result.get(f"series_by_{dimension}_match", {}).items():
                        counted[match] = counted.get(match, 0) + series
                add_counts(left_out_now, result["left_out"])
                add_counts(totals, {key: result[key] for key in ("not_matched", "missing")})
                for reason, rows in result.get("not_loaded", {}).items():
                    not_loaded[reason] = not_loaded.get(reason, 0) + rows
                slowest.append((result["seconds"], result["block"], result["rows"]))
            elif result["status"] == "excluded":
                excluded_now[result["block"]] = {"error": result["error"][:160], "rows": result["excluded_rows"]}
            else:
                rejected_now.append({"block": result["block"], "error": result["error"][:160]})

        def failure(c: dict[str, Any], exc: BaseException, cause: str = "") -> dict[str, Any]:
            prefix = f"{cause}; " if cause else ""
            return {"block": c["block"], "status": "failed", "error": f"{prefix}{type(exc).__name__}: {exc}"}

        # Workers start clean (spawn): the parent has read Iceberg metadata through Arrow's S3 client by now,
        # and a forked copy of that state is not safe to use.
        clean = multiprocessing.get_context("spawn")
        removable = max(MIN_REMOVABLE, int(p["held"] * MAX_REMOVE_SHARE))
        removal_refused = len(p["gone"]) if len(p["gone"]) > removable else 0
        if p["gone"] and not removal_refused:
            commit(removed=p["gone"])
        for group in range(len(GROUPS)):  # a group is finished, its large blocks included, before the next starts
            queue = [c for c in todo if groups[c["block"]] == group and c["rows"] <= BIG_ROWS]
            serial = [c for c in todo if groups[c["block"]] == group and c["rows"] > BIG_ROWS]
            while queue and time.monotonic() < deadline and not catalog_budget.ceiling_reached():
                broken = False
                with ProcessPoolExecutor(max_workers=args.workers, mp_context=clean) as pool:
                    running: dict = {}
                    while (queue or running) and not broken:
                        while (
                            queue
                            and len(running) < args.workers
                            and time.monotonic() < deadline
                            and not catalog_budget.ceiling_reached()
                        ):
                            c = queue.pop(0)
                            running[pool.submit(work, source, c, lookups, args.memory, tmp_root, prefix)] = c
                        if not running:
                            break
                        finished, _ = wait(running, timeout=60, return_when=FIRST_COMPLETED)
                        for f in finished:
                            c = running.pop(f)
                            try:
                                account(f.result())
                            except BrokenProcessPool:  # a worker was killed (memory): unknown which; retry alone
                                serial.append(c)
                                broken = True
                            except Exception:  # not a verdict on the block (memory, storage): once more, alone
                                serial.append(c)
                        if len(pending) >= COMMIT_EVERY or (
                            pending and time.monotonic() - last_commit > COMMIT_SECONDS
                        ):
                            commit()
                    if broken:
                        serial += list(running.values())
                        pool.shutdown(wait=False, cancel_futures=True)
                commit()
            for c in sorted(serial, key=lambda c: c["rows"]):
                # the budget is checked before a block starts: one that cannot finish in the time left waits
                if (
                    c["bytes"] / SERIAL_BYTES_PER_MINUTE > (deadline - time.monotonic()) / 60
                    or catalog_budget.ceiling_reached()
                ):
                    waiting.append(c["block"])
                    continue
                with ProcessPoolExecutor(max_workers=1, mp_context=clean) as alone:  # a kill fails that block only
                    future = alone.submit(work, source, c, lookups, "10GB", tmp_root, prefix)
                    workers = list((alone._processes or {}).values())  # kept to read the exit code if it dies
                    try:
                        account(future.result())
                    except BrokenProcessPool as exc:
                        from ingestion.to_bronze.eurostat.entities import worker_exit

                        account(failure(c, exc, worker_exit(workers)))
                    except Exception as exc:
                        account(failure(c, exc))
                commit()
        left = len(todo) - totals["built"] - len(rejected_now) - len(excluded_now)
        if left == 0 and not removal_refused and only is None:  # every block is checked against this map
            # property commits are idempotent, so a refused request (429) or a dropped connection is retried
            for name, key, value in (
                ("geography", MAP_DIGEST, p["map_digest"]),
                ("breakdown_member", PROMOTION_DIGEST, p["promotion_digest"]),
                ("measures", ASSIGNMENT_DIGEST, p["assignment_digest"]),
            ):

                def set_digest(name=name, key=key, value=value):
                    with p["tables"][name].refresh().transaction() as tx:
                        tx.set_properties({key: value})

                bf.retry(set_digest, f"{name} digest")
    finally:
        shutil.rmtree(lookup_dir, ignore_errors=True)
    minutes = (time.monotonic() - started) / 60
    result = "complete" if left == 0 else ("failures" if failed else "incomplete_time_budget")
    summary = {
        "operation": f"{source}-gold-observations",
        "result": "removal_refused" if removal_refused else result,
        "blocks_in_silver": p["blocks"],
        "todo": len(todo),
        # a block whose group nothing decided (no geography read) is counted apart, not with the countries
        "todo_by_group": dict(
            zip(
                (*group_names, NOT_READ),
                [sum(1 for c in todo if c["block"] in decided and groups[c["block"]] == g) for g in range(3)]
                + [sum(1 for c in todo if c["block"] not in decided)],
                strict=True,
            )
        ),
        "built_by_group": dict(zip((*group_names, NOT_READ), built_by_group, strict=True)),
        "remapped_geography": p["remapped"],
        "remapped_promotion": p["remapped_promotion"],
        "remapped_assignment": p["remapped_assignment"],
        "rows_by_fact": dict(sorted(rows_by_fact.items())),
        "left_out": dict(sorted(left_out_now.items())),
        "notes": [note for r in built for note in r.get("notes", [])],
        "remaining": left,
        # the activity's R2 Data Catalog ceiling stopped new blocks (#3695): the next run continues, as after time
        "stopped_on_catalog_ceiling": catalog_budget.ceiling_reached() and left > 0,
        **totals,
        "removed": 0 if removal_refused else len(p["gone"]),
        "removal_refused": removal_refused,
        "rejected": len(rejected_now),
        "rejected_blocks": rejected_now[:8],
        "rejected_earlier": len(p["rejected"]),
        # explained exclusions (EXCLUDED), apart from the rejections: this run's, their Silver rows with a value, and
        # those recorded earlier
        "blocks_excluded": len(excluded_now),
        "excluded_rows": sum(e["rows"] for e in excluded_now.values()),
        "excluded_blocks": [{"block": b, "error": e["error"]} for b, e in list(excluded_now.items())[:5]],
        "excluded_earlier": len(p["excluded"]),
        "failed": len(failed),
        "failed_blocks": failed[:5],
        "waiting_for_a_longer_run": waiting[:8],
        "slowest": [list(s) for s in sorted(slowest, reverse=True)[:5]],
        "worker_seconds": {phase: round(seconds) for phase, seconds in sorted(phase_seconds.items())},
        "commit_seconds": round(commit_seconds),
        "commit_wall": {k: round(v, 1) for k, v in commit_wall.items()},
        # table seconds summed over the tables (the tables before measures are committed side by side)
        "commit_phase_seconds": {
            phase: round(sum(t["seconds"][phase] for t in commit_tables.values()), 1) for phase in et.PHASES
        },
        "commit_phases": commit_phases(commit_tables),
        "minutes": round(minutes, 1),
        "rows_per_minute": round(totals["rows"] / minutes) if minutes else 0,
        "series_by_age_match": dict(sorted(matches_by["age"].items())),
        "series_by_sex_match": dict(sorted(matches_by["sex"].items())),
    }
    if SOURCES[source].get("not_loaded"):  # Silver rows of the built blocks = rows + these
        summary["not_loaded"] = not_loaded
    print(json.dumps(summary, sort_keys=True), flush=True)
    clean_run = left == 0 and not rejected_now and not removal_refused  # exclusions alone keep it a notice
    # the per-table phases have notices of their own: with them the summary would pass the annotation limit
    annotate(
        "notice" if clean_run else "warning",
        f"{source} gold observations",
        {k: v for k, v in summary.items() if k != "commit_phases"},
    )
    annotate_commit_phases(source, summary["commit_phases"])
    covered = coverage(
        source,
        p,
        built,
        set() if removal_refused else set(p["gone"]),
        {block: e["rows"] for block, e in excluded_now.items()},
    )
    if only is not None:
        covered["filter"] = sorted(only)[:10]  # the numbers are the source's, whatever the filter
    annotate("notice", f"{source} gold coverage", covered)
    return {**summary, "coverage": covered}
