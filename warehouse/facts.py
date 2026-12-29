#!/usr/bin/env python3
"""gold.facts: the curated feed of the subject facts (Gold redesign P4 PR 5, #3665 choices 3, 4 and 7).

Every registered Gold build stage of the dbt project (a model `poc_build_<x>` named by `poc_source__<source>()` in
warehouse/macros/sources/<source>.sql, built as the table gold_stage.<alias>; docs/source-registration.md) is one
curated block. After the model build of a platform run (and before gold.publish) its rows take the fact projection of
the per-block writer (warehouse/observations.py: gold_observations.sql, FACT_COLUMNS, FACT_SORT, the grain checks of
split_rows) and go, one file per block and fact, into the subject facts gold.fact_<subject_area>_<frequency>, partition
gold_block = curated:<block model>; the per-block feed writes rule:<source>:<block> into the same tables, so the two
feeds never replace each other's files:

  04_gold/curated/<fact>/<block model>/<recipe>.<content>.parquet

The projection is the per-block writer's, with three inputs of the curated feed: `measures` is gold.dim_indicator
(the curated, hand-key measures: indicator_sk, source_sk and the subject area dbt decides from seed_rows/
indicator_subject), `combinations` is gold_curated_combinations.sql (breakdown_sk as dbt's poc_breakdown_sk(), over
poc_breakdown_dataset_key(): the registrations' `breakdown_dataset` expressions), and gold_block is the curated block.
A build row of a frequency without a fact word (ops/gold_shape.yaml; GUS BDL and DBW keep periods the calendar cannot
place as frequency X, without a date_key) is left out before the projection, as the five frequency facts left it out
(retired in P4 PR 7), and counted (`rows_without_fact_frequency`). A row whose measure has no statistical subject area
(dim_indicator '_U', an event or snapshot subject) goes to no fact: it is counted (`unassigned_rows`); since the five
frequency facts were retired (P4 PR 7) no Gold table holds it, and gold.publish names such a KPI measure
(`unassigned`). A hand key never ends `@<frequency>` (a rule key always does), so a curated row never
shares a series_key with a rule row.

Checks before a block is accepted (as the per-block writer): one projected row per build row, every key not null,
series_key × date_key unique, no hand key ending `@<frequency>`, and the grain both ways (series_key one to one with
indicator_sk, geography_sk, breakdown_sk). A block that fails them is rejected: its earlier files stay, the run goes on
with the other blocks, and the activity fails at the end, so gold.publish does not run after it (pipeline.yml).

A block is rebuilt only when its recipe changed: the build table's file names (dbt writes new files when it rebuilds a
table), the SQL and columns of the projection, and the subject areas and keys gold.dim_indicator gives the measures of
the block's source systems. Each file name ends with the number of facts the block was written to, so a run that stops
between the commits of two facts rebuilds the block next time. A block that is no longer registered leaves every fact
(at most MAX_REMOVE_SHARE of the held blocks per run, as the per-block writer); a registered block whose table does not
exist (a source before its first build) is waiting and keeps what the facts hold. Reads only the table file lists to
plan, plus one column (source_system) of each block's files.
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from typing import Any

from ingestion.common import bronze_files as bf
from ingestion.common import catalog_budget
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse import observations as ob
from warehouse.facts_parts.plan import (
    RULE_BLOCK,
    block_sources,
    curated_state,
    dataset_expression,
    export_indicator,
    gold_block,
    matches,
    pairs_digest,
)
from warehouse.facts_parts.write import COMBINATIONS, KEPT_ROWS, NOT_NULL, PROJECTION, REJECT_IF, work

ROOT = Path(__file__).resolve().parent.parent

SOURCE_MACROS = ROOT / "warehouse" / "macros" / "sources"

STAGE_MODELS = ROOT / "warehouse" / "models" / "gold_stage"

STAGE_NAMESPACE = "gold_stage"

BIG_ROWS = 20_000_000  # blocks with more build rows are built alone, with the full memory limit

SERIAL_ROWS_PER_MINUTE = 2_000_000  # a block built alone starts only when its estimate fits the time left

READ_THREADS = 8  # blocks whose source systems are read at once (planning)

# The registration of a block (macros/source_registration.sql), read as ops/repo_check.py `registrations` reads it.
REGISTRATION = re.compile(r"\{%-?\s*macro\s+poc_source__(\w+)\s*\(\s*\)\s*-?%\}(.*?)\{%-?\s*endmacro", re.S)

BLOCK_MODEL = re.compile(r"['\"]block_model['\"]\s*:\s*['\"](\w+)['\"]")

BREAKDOWN_DATASET = re.compile(r"['\"]breakdown_dataset['\"]\s*:\s*'([^'{}]+)'")

ALIAS = re.compile(r"alias\s*=\s*['\"]([a-z0-9_]+)['\"]")


def registrations() -> dict[str, dict[str, Any]]:
    """Block model -> {"sources": [source_system of the registration], "table": (gold_stage, alias),
    "breakdown_dataset": expression or None}, from warehouse/macros/sources/*.sql and the models' aliases."""
    found: dict[str, dict[str, Any]] = {}
    for path in sorted(SOURCE_MACROS.glob("*.sql")):
        for source, body in REGISTRATION.findall(path.read_text(encoding="utf-8")):
            model = BLOCK_MODEL.search(body)
            if model is None:
                raise RuntimeError(f"{path.name}: poc_source__{source} names no 'block_model' (ops/repo_check.py)")
            expression = BREAKDOWN_DATASET.search(body)
            if "breakdown_dataset" in body and expression is None:
                raise RuntimeError(f"{path.name}: poc_source__{source}: 'breakdown_dataset' is not a plain SQL string")
            name = model.group(1)
            if name in found:
                raise RuntimeError(f"Gold block {name} is registered twice ({source} and {found[name]['sources']})")
            stage = STAGE_MODELS / f"{name}.sql"
            if not stage.exists():
                raise RuntimeError(f"{path.name}: block model {name} is not warehouse/models/gold_stage/{name}.sql")
            alias = ALIAS.search(stage.read_text(encoding="utf-8"))
            found[name] = {
                "sources": [source],
                "table": (STAGE_NAMESPACE, alias.group(1) if alias else name),
                "breakdown_dataset": " ".join(expression.group(1).split()) if expression else None,
            }
    if not found:
        raise RuntimeError("no registered Gold block (warehouse/macros/sources/*.sql); nothing is built or removed")
    return found


def code_digest(dataset: str) -> str:
    """Digest of the SQL and the shape of the curated projection: with a block's files and its measures' assignment
    it decides the block's fact files."""
    digest = sha256()
    for model in (COMBINATIONS, PROJECTION):
        digest.update((ob.MODELS / f"{model}.sql").read_bytes())
    digest.update(
        json.dumps(
            [
                dataset,
                RULE_BLOCK,
                KEPT_ROWS,
                NOT_NULL,
                REJECT_IF,
                ob.FACT_COLUMNS,
                ob.FACT_SORT,
                sorted(ob.fact_frequencies().items()),
                ob.statistical_subjects(),
            ]
        ).encode()
    )
    return digest.hexdigest()[:12]


def plan(cat, namespace: str, only: set[str] | None, lookup_dir: Path) -> dict[str, Any]:
    """What each registered block needs, from the file lists: build (new build files, new code, a changed measure
    assignment, or a partial earlier commit), nothing (current), waiting (no table yet), empty (a table without rows:
    the block holds nothing in any fact) or removal (no longer registered)."""
    from pyiceberg.exceptions import NoSuchTableError

    regs = registrations()
    dataset = dataset_expression(regs)
    digest = code_digest(dataset)
    paths, by_source = export_indicator(cat, lookup_dir)
    facts = ob.fact_tables(cat, namespace)
    held = {name: curated_state(table) for name, table in facts.items()}  # fact -> block -> files
    held_blocks = set().union(*(set(s) for s in held.values())) if held else set()
    items, waiting, empty = [], [], []
    for model, reg in sorted(regs.items()):
        if not matches(only, model):
            continue
        try:
            table = bf.retry(lambda t=reg["table"]: cat.load_table(t), "build_table")
        except NoSuchTableError:
            waiting.append(model)
            continue
        data, deletes = ob.dbt_table_files(table)
        rows = ob.table_rows(table)
        if not data or rows == 0:
            empty.append(model)
            continue
        item: dict[str, Any] = {
            "model": model,
            "paths": sorted(data),
            "bytes": sum(data.values()),
            "rows": rows,
            "files": sha256("\n".join(et.recipe_of(p) for p in sorted([*data, *deletes])).encode()).hexdigest()[:16],
        }
        if deletes:
            item["scan"] = {"table": list(reg["table"]), "snapshot_id": table.current_snapshot().snapshot_id}
        items.append(item)
    with ThreadPoolExecutor(max_workers=READ_THREADS) as pool:
        for item, sources in zip(items, pool.map(block_sources, items), strict=True):
            item["sources"] = sources
            item["recipe"] = f"{item['files']}.{digest}.{pairs_digest(by_source, sources)}"
    todo, complete = [], []
    for item in items:
        files = {name: state[item["model"]] for name, state in held.items() if item["model"] in state}
        recipes = {ob.recipe_of_file(p) for paths_ in files.values() for p in paths_}
        current = (
            len(recipes) == 1
            and all(len(p) == 1 for p in files.values())
            and next(iter(recipes)).startswith(item["recipe"] + ".")
            and next(iter(recipes)).rsplit(".", 1)[1] == str(len(files))
        )
        if current:
            complete.append(item["model"])
        else:
            todo.append(item)
    registered = set(regs)
    gone = sorted(b for b in held_blocks if b not in registered and matches(only, b))
    # a block whose table has no rows holds nothing: its earlier files leave the facts
    emptied = sorted(b for b in empty if b in held_blocks)
    return {
        "registered": len(regs),
        "selected": len(items) + len(waiting) + len(empty),
        "todo": todo,
        "complete": complete,
        "waiting": waiting,
        "empty": empty,
        "gone": gone,
        "emptied": emptied,
        "held": len(held_blocks),
        "held_by_fact": held,
        "dataset": dataset,
        "digest": digest,
        "paths": paths,
        "build_rows": sum(i["rows"] for i in items),
    }


def run(argv=None) -> dict[str, Any]:
    """One run of the curated feed; returns its summary (``result`` says how it ended)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--minutes", type=float, default=100, help="time budget; unfinished blocks wait for the next run"
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="block models or globs: the run builds and removes only these")
    parser.add_argument("--memory", default="4GB", help="DuckDB memory per worker for small blocks")
    parser.add_argument("--trial", default="", help="scratch namespace and prefix (Dev trials): writes only there")
    args = parser.parse_args(argv)
    namespace, prefix = "gold", "04_gold/"
    if args.trial:
        if not args.trial.startswith("zz_dev_"):
            raise SystemExit("--trial must name a zz_dev_ namespace")
        namespace, prefix = args.trial, f"{args.trial}/gold/"
    started = time.monotonic()
    deadline = started + args.minutes * 60
    cat = bf.retry(catalog, "catalog")
    only = {b.upper() for b in args.only} if args.only else None
    tmp_root = os.environ.get("DUCKDB_TEMP_DIRECTORY") or tempfile.gettempdir()
    Path(tmp_root).mkdir(parents=True, exist_ok=True)
    lookup_dir = Path(tempfile.mkdtemp(prefix="gold-facts-lookups-", dir=tmp_root))
    built: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    left_for_time: list[str] = []
    pending: list[dict[str, Any]] = []
    rows_by_fact: dict[str, int] = {}
    unassigned: dict[str, int] = {}
    unassigned_detail: list[list] = []
    no_fact_frequency: dict[str, int] = {}  # build rows of a frequency without a fact word (GUS's unplaced X)
    try:
        p = plan(cat, namespace, only, lookup_dir)
        held = {name: set(blocks) for name, blocks in p["held_by_fact"].items()}  # kept current by commit()
        ensured: dict[str, Any] = {}

        def commit(removed: list[str] | None = None) -> None:
            """The finished blocks into the facts, one commit per fact, side by side: a fact takes the blocks whose
            rows it gets and gives up (an empty list) those it held whose rows now go elsewhere or that left."""
            nonlocal pending
            ok = [r for r in pending if r["status"] == "ok"]
            commits = []
            for name in sorted({n for r in ok for n in r["fact_uris"]} | set(held)):
                wanted = {r["model"]: [r["fact_uris"][name]] for r in ok if name in r["fact_uris"]}
                wanted.update(
                    {r["model"]: [] for r in ok if name not in r["fact_uris"] and r["model"] in held.get(name, ())}
                )
                wanted.update({b: [] for b in removed or [] if b in held.get(name, ())})
                if not wanted:
                    continue
                if name not in ensured:
                    ensured[name] = ob.ensure_fact(cat, (namespace, name))
                commits.append(((namespace, name), {gold_block(b): u for b, u in wanted.items()}))
                held[name] = (held.get(name, set()) | {b for b, u in wanted.items() if u}) - {
                    b for b, u in wanted.items() if not u
                }
            with ThreadPoolExecutor(max_workers=ob.COMMIT_THREADS) as pool:
                list(
                    pool.map(
                        lambda c: et.replace(
                            cat, c[0], ob.FACT_PARTITION, c[1], [ob.FACT_PARTITION], "curated-gold-facts"
                        ),
                        commits,
                    )
                )
            built.extend(ok)
            pending = []

        def account(result: dict[str, Any]) -> None:
            ob.worker_catalog_calls(result)  # the worker's catalog requests count for this activity (#3695)
            for frequency, rows in result.get("no_fact_frequency", {}).items():
                no_fact_frequency[frequency] = no_fact_frequency.get(frequency, 0) + rows
            if result["status"] == "failed":
                failed.append({"model": result["model"], "error": result["error"][:300]})
            elif result["status"] == "rejected":
                rejected.append({"model": result["model"], "error": result["error"][:300]})
            else:
                pending.append(result)
                for name, rows in result["fact_rows"].items():
                    rows_by_fact[name] = rows_by_fact.get(name, 0) + rows
                if result["unassigned"]:
                    unassigned[result["model"]] = result["unassigned"]
                    unassigned_detail.extend([result["model"], *r] for r in result.get("unassigned_by", []))

        removable = max(ob.MIN_REMOVABLE, int(p["held"] * ob.MAX_REMOVE_SHARE))
        # an unregistered block and one whose build table is now empty both leave the facts, within one cap (an empty
        # dbt table is more often a build fault than a source that emptied)
        candidates = p["gone"] + p["emptied"]
        removal_refused = len(candidates) if len(candidates) > removable else 0
        leaving = [] if removal_refused else candidates
        if leaving:
            commit(removed=leaving)
        clean = multiprocessing.get_context("spawn")
        todo = sorted(p["todo"], key=lambda i: i["rows"])
        queue = [i for i in todo if i["rows"] <= BIG_ROWS]
        serial = [i for i in todo if i["rows"] > BIG_ROWS]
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
                    item = queue.pop(0)
                    running[pool.submit(work, item, p["paths"], p["dataset"], args.memory, tmp_root, prefix)] = item
                if not running:
                    break
                finished, _ = wait(running, timeout=60, return_when=FIRST_COMPLETED)
                for future in finished:
                    item = running.pop(future)
                    try:
                        account(future.result())
                    except BrokenProcessPool:  # a worker was killed (memory): unknown which; retried alone
                        serial.append(item)
                        broken = True
                    except Exception:  # not a verdict on the block (storage, memory): once more, alone
                        serial.append(item)
                if len(pending) >= ob.COMMIT_EVERY:
                    commit()
            if broken:
                serial += list(running.values())
                pool.shutdown(wait=False, cancel_futures=True)
        left_for_time += [i["model"] for i in queue]
        commit()
        for item in sorted(serial, key=lambda i: i["rows"]):
            if (
                item["rows"] / SERIAL_ROWS_PER_MINUTE > (deadline - time.monotonic()) / 60
                or catalog_budget.ceiling_reached()
            ):
                left_for_time.append(item["model"])
                continue
            with ProcessPoolExecutor(max_workers=1, mp_context=clean) as alone:  # a kill fails this block only
                try:
                    account(alone.submit(work, item, p["paths"], p["dataset"], "10GB", tmp_root, prefix).result())
                except Exception as exc:
                    failed.append({"model": item["model"], "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            commit()
    finally:
        shutil.rmtree(lookup_dir, ignore_errors=True)
    if rejected or failed or removal_refused:
        result = "rejected" if rejected else ("failures" if failed else "removal_refused")
    else:
        result = "incomplete_time_budget" if left_for_time else "complete"
    summary = {
        "operation": "curated-gold-facts",
        "namespace": namespace,
        "result": result,
        "stopped_on_catalog_ceiling": catalog_budget.ceiling_reached() and bool(left_for_time),  # #3695
        "registered": p["registered"],
        "selected": p["selected"],
        "build_rows": p["build_rows"],
        "complete_before": len(p["complete"]),
        "todo": len(p["todo"]),
        "built": len(built),
        "rows_in_facts": sum(rows_by_fact.values()),
        "rows_by_fact": dict(sorted(rows_by_fact.items())),
        "facts": len(rows_by_fact),
        "unassigned_rows": sum(unassigned.values()),
        "unassigned_by_block": dict(sorted(unassigned.items(), key=lambda kv: -kv[1])[:10]),
        "unassigned_detail": unassigned_detail[:12],
        "rows_without_fact_frequency": dict(sorted(no_fact_frequency.items())),
        "waiting": p["waiting"][:10],
        "empty": p["empty"][:10],
        "removed": 0 if removal_refused else len(p["gone"]) + len(p["emptied"]),
        "removal_refused": removal_refused,
        "emptied": len(p["emptied"]),
        "rejected": len(rejected),
        "rejected_blocks": rejected[:5],
        "failed": len(failed),
        "failed_blocks": failed[:5],
        "remaining": len(left_for_time),
        "remaining_blocks": left_for_time[:8],
        "slowest": sorted(([r["seconds"], r["model"], r["rows"]] for r in built), reverse=True)[:5],
        "minutes": round((time.monotonic() - started) / 60, 1),
    }
    print(json.dumps(summary, sort_keys=True, default=str), flush=True)
    annotate("notice" if result == "complete" else "warning", "gold facts (curated feed)", summary)
    return summary


def activity(minutes: float, block_filter: str = "") -> int:
    """The Pipeline activity ``gold.facts`` (run.py): every registered curated block whose recipe changed, or the
    block models of the filter (comma separated, globs). A run that reaches its time budget ends green with a warning
    (the next run continues: no block is half written); a rejected or failed block, or a refused removal, fails the
    activity (1), so gold.publish does not run after it."""
    argv = ["--minutes", f"{max(minutes, 5):.0f}"]
    patterns = [part.strip() for part in block_filter.replace(" ", ",").split(",") if part.strip()]
    if patterns and "*" not in patterns:
        argv += ["--only", *patterns]
    return 0 if run(argv)["result"] in ("complete", "incomplete_time_budget") else 1


if __name__ == "__main__":
    raise SystemExit(0 if run()["result"] == "complete" else 2)
