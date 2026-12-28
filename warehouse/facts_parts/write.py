"""Makes the rows of one block.

Moved here from warehouse/facts.py by FACTS-010.
Holds, unchanged: PROJECTION, COMBINATIONS, NOT_NULL, REJECT_IF, KEPT_ROWS, UNPLACED_FREQUENCIES,
fact_frequency_rows, work.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any

from ingestion.common.r2 import req
from warehouse import observations as ob
from warehouse.facts_parts.plan import FEED, RULE_BLOCK, gold_block

PROJECTION = ob.TABLES["observations"]["model"]  # gold_observations.sql, the per-block writer's fact projection

COMBINATIONS = "gold_curated_combinations"

NOT_NULL = ob.TABLES["observations"]["not_null"]

REJECT_IF = "ends_with(measure_key, '@' || frequency)"  # a hand key never ends `@<frequency>` (rule keys always do)

KEPT_ROWS = "frequency in (select frequency from fact_frequency)"  # fact_frequency_rows: the rows a fact can take

UNPLACED_FREQUENCIES = {"X"}  # GUS periods the calendar cannot place: left out and counted, as the old facts did


def fact_frequency_rows(
    inputs: list[str], frequencies: str, work_dir: Path, memory: str
) -> tuple[str | list[str] | None, dict[str, int]]:
    """The block's build rows of a frequency that has a fact word (ops/gold_shape.yaml), as one local file, and the
    other rows counted by frequency: they go to no fact, as the retired five frequency facts never held them (GUS BDL
    and DBW keep periods the calendar cannot place as frequency X without a date_key). None when no row is left."""
    from warehouse import entity

    files = ", ".join("'" + str(p).replace("'", "") + "'" for p in inputs)
    words = str(frequencies).replace("'", "")
    target = work_dir / "build.parquet"
    con = entity._connect(memory, str(work_dir))
    try:
        con.execute(f"create view fact_frequency as select * from read_parquet('{words}')")
        con.execute(f"create view build as select * from read_parquet([{files}])")
        others = dict(
            con.execute(
                f"select coalesce(frequency, 'null'), count(*) from build where not coalesce({KEPT_ROWS}, false) "
                "group by 1"
            ).fetchall()
        )
        kept = con.execute(f"select count(*) from build where {KEPT_ROWS}").fetchone()[0]
        if kept and others:
            con.execute(
                f"COPY (select * from build where {KEPT_ROWS}) TO '{str(target).replace(chr(39), '')}' "
                f"(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE {ob.ROW_GROUP})"
            )
    finally:
        con.close()
    if not kept:
        return None, others
    return (str(target) if others else inputs), others


def work(item: dict[str, Any], paths: dict[str, str], dataset: str, memory: str, tmp_root: str, prefix: str) -> dict:
    """One curated block: its build files read once, the combination keys, the fact projection with its checks, the
    split into one sorted file per subject fact (grain both ways), and the uploads. Runs in a worker process."""
    from ingestion.common import r2
    from warehouse import entity

    model = item["model"]
    out: dict[str, Any] = {"model": model, "rows": item["rows"]}
    work_dir = Path(tempfile.mkdtemp(prefix=f"gold-facts-{model}-", dir=tmp_root))
    started = time.monotonic()
    calls_before = dict(r2.CATALOG_CALLS)
    try:
        client, bucket = ob.worker_client(), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
        if item.get("scan"):
            inputs = ob.scan_local(item["scan"], work_dir)
        else:
            inputs = ob.fetch(client, {"build": item["paths"]}, work_dir)["build"]
        inputs, out["no_fact_frequency"] = fact_frequency_rows(inputs, paths["fact_frequency"], work_dir, memory)
        unexpected = sorted(set(out["no_fact_frequency"]) - UNPLACED_FREQUENCIES)
        if unexpected:  # only GUS's unplaced periods may stay out of the facts; anything else is a build fault
            counts = {f: out["no_fact_frequency"][f] for f in unexpected}
            out.update(status="rejected", error=f"rows of a frequency without a fact word: {counts}")
            return out
        recipe = f"{item['recipe']}.0"
        if inputs is None:  # no row of a frequency with a fact (e.g. only GUS's unplaced periods, X)
            out.update(status="ok", fact_uris={}, fact_rows={}, unassigned=0, recipe=recipe)
            return out
        replace = {ob.DATASET_MARK: dataset} if dataset != ob.DATASET_MARK else {}
        try:
            combinations = work_dir / "combinations.parquet"
            entity.apply(
                COMBINATIONS,
                inputs,
                combinations,
                not_null=("dataset_key", "breakdown_sk"),
                same_rows=False,
                unique_key=("dataset_key", "breakdown_json"),
                memory_limit=memory,
                temp_directory=str(work_dir),
                source_view="build",
                row_group_size=ob.ROW_GROUP,
                replace=replace or None,
            )
            projected = entity.apply(
                PROJECTION,
                inputs,
                work_dir / "rows.parquet",
                not_null=NOT_NULL,
                same_rows=True,
                unique_key=("series_key", "date_key"),
                reject_if=REJECT_IF,
                lookups={"combinations": str(combinations), **paths},
                memory_limit=memory,
                temp_directory=str(work_dir),
                source_view="build",
                row_group_size=ob.ROW_GROUP,
                replace={**replace, RULE_BLOCK: f"'{gold_block(model)}' as gold_block"},
            )
            if projected["rows"] == 0:
                raise entity.EntityModelError("no row")
            facts = ob.split_rows(work_dir, memory)  # grain both ways, then one sorted file per table
        except entity.EntityModelError as exc:  # a verdict on the block under this recipe
            out.update(status="rejected", error=str(exc)[:1000])
            return out
        unassigned = facts.pop("observations", 0)
        if unassigned:  # rows no subject fact takes: by subject area and frequency, for the run summary
            rows = str(work_dir / "rows.parquet").replace("'", "''")
            con = entity._connect(memory, str(work_dir))
            try:
                out["unassigned_by"] = [
                    list(r)
                    for r in con.execute(
                        "select coalesce(m.subject_area, '(no dim_indicator row)'), r.frequency, count(*), "
                        "count(distinct r.measure_key), min(r.measure_key) "
                        f"from read_parquet('{rows}') as r "
                        f"left join read_parquet('{paths['measures'].replace(chr(39), '')}') as m using (measure_key) "
                        "where r.fact_table = 'observations' group by all order by 3 desc limit 10"
                    ).fetchall()
                ]
            finally:
                con.close()
        recipe = f"{item['recipe']}.{len(facts)}"

        def put(name: str) -> str:
            path = work_dir / f"{name}.parquet"
            content = sha256(path.read_bytes()).hexdigest()[:16]
            return ob.upload_new(
                client, bucket, f"{prefix}{FEED}/{name}/{model}/{recipe}.{content}.parquet", path, recipe
            )

        with ThreadPoolExecutor(max_workers=ob.IO_THREADS) as pool:
            names = sorted(facts)
            out["fact_uris"] = dict(zip(names, pool.map(put, names), strict=True))
        out.update(status="ok", fact_rows=facts, unassigned=unassigned, recipe=recipe)
        return out
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        out["seconds"] = round(time.monotonic() - started, 1)
        out["catalog_calls"], out["pid"] = r2.catalog_calls_since(calls_before), os.getpid()  # #3695
