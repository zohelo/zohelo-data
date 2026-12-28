"""Makes the rows of one block.

Moved here from warehouse/observations.py by FACTS-002.
Holds, unchanged: IO_THREADS, LABELS, DATASET_MARK, DATASET_MODELS, EXCLUDED, ASSIGNED, assignment_pairs_digest,
geography_digest, promotion_pairs_digest, build_stages, build_stage, fetch, split_rows, dataset_replacement,
unplaced_rows, work, _CLIENT, worker_client, upload_new, worker_catalog_calls.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any

import duckdb

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import THROTTLE, req, s3
from warehouse import entity
from warehouse.build_parts import places
from warehouse.observations_parts import left_out, value_rule
from warehouse.observations_parts.blocks import ROW_GROUP, scan_local
from warehouse.observations_parts.settings import COMBINATIONS, EMPTY, FACT_COLUMNS, FACT_SORT, SOURCES, TABLES

# Storage requests of one block sent at once (downloads of its files, uploads of its four Gold files). With
# 3 workers at most 12 requests are open at once.
IO_THREADS = 4

# The dataset of the combination dimension (docs/model.md "Source-specific dimensions on subject facts", rule 1): the
# block, or a finer part of it a source declares (SOURCES `breakdown_dataset`: an expression over the build stage's
# columns, constant within a series, whose value starts with `<source_system>:<block_id>:`; checked per combination,
# bad_dataset). The models that read it hold the marked default; work() puts the declared expression in its place, or,
# for a source that declares none, the block's key as a literal (one value per block: no text built per row).
DATASET_MARK = "/* breakdown_dataset */ source_system || ':' || block_id"

DATASET_MODELS = (COMBINATIONS["model"], "gold_series", "gold_observations")

LABELS = "gold_breakdown_labels"  # a source without a code list of its breakdowns (SOURCES `breakdown_labels`)

# A block that builds no row because every Silver row with a value sits on a period the calendar cannot place
# (gold-coverage decisions 6 and 10; #3689: Eurostat NAP `9999`) is recorded in the rejected table, keyed like a
# rejection (a new Silver version, rule or map retries it), with an error that starts with EXCLUDED: an explained
# exclusion, reported apart from the rejections. Its row count ends the error (EXCLUDED_ROWS).
EXCLUDED = "excluded: "

ASSIGNED = ("domain_key", "subject_area", "additivity", "additivity_basis")

# The start of the error of a block whose before_replace check broke off: a failure of the check, not a verdict
# on the block (status failed; the next run tries the block again)
CHECK_FAILED = "check failed: "


def assignment_pairs_digest(rows: list[tuple]) -> str:
    """Digest of a block's measures and what the lists assign them (measure_key and ASSIGNED: the rows of
    gold.<source>_measures that assignment_remapped compares with the lists)."""
    return sha256(json.dumps(sorted([v or "" for v in r] for r in rows)).encode()).hexdigest()[:8]


def upload_new(client, bucket: str, key: str, path: Path, recipe: str) -> str:
    """Upload a Gold file under a key that is never rewritten. The key ends in a digest of the bytes; an
    object already under it with the same digest is the same file (a repeated attempt) and is kept; one
    with other bytes is never deleted or replaced: the run stops, because a table may point to it."""
    import botocore.exceptions

    digest = sha256(path.read_bytes()).hexdigest()
    try:
        held = (client.head_object(Bucket=bucket, Key=key).get("Metadata") or {}).get("sha256")
    except botocore.exceptions.ClientError as exc:
        if str(exc.response.get("Error", {}).get("Code", "")) not in {"404", "NoSuchKey", "NotFound"}:
            raise
        held = None
    if held == digest:
        return f"s3://{bucket}/{key}"
    if held is not None:
        raise RuntimeError(f"{key}: another file is stored under this key; it is not replaced")
    metadata = {"sha256": digest, "raw-sha256": recipe}
    client.upload_file(
        str(path), bucket, key, ExtraArgs={"ContentType": "application/vnd.apache.parquet", "Metadata": metadata}
    )
    if (client.head_object(Bucket=bucket, Key=key).get("Metadata") or {}).get("sha256") != digest:
        raise RuntimeError(f"Gold upload verification failed: {key}")
    return f"s3://{bucket}/{key}"


def geography_digest(pairs: list[tuple[str | None, str]]) -> str:
    """Digest of a block's geography codes and the areas they map to."""
    return sha256(json.dumps(sorted(pairs, key=lambda p: (p[0] or "", p[1]))).encode()).hexdigest()[:8]


def promotion_pairs_digest(members: list[tuple]) -> str:
    """Digest of a block's breakdown codes and their promotion (dimension_id, code, promoted_to, conformed_key,
    match_type: the rows of gold.<source>_breakdown_member that promotion_remapped compares with the maps)."""
    return sha256(json.dumps(sorted([v or "" for v in m] for m in members)).encode()).hexdigest()[:8]


def build_stages(source: str) -> dict[str | None, str]:
    """Block -> its build stage; one stage under None for a source whose blocks share it."""
    spec = SOURCES[source]
    if "tables" in spec:
        return {block: stage for block, (_, stage) in spec["tables"].items()}
    return {None: spec["build"]}


def build_stage(source: str, block: str) -> str:
    stages = build_stages(source)
    return stages[block] if block in stages else stages[None]


_CLIENT: list = []  # the worker process's storage client, made on its first block and kept (open connections)


def worker_client():
    """One storage client per process: a client per block opened new connections to R2 for every block."""
    if not _CLIENT:
        _CLIENT.append(s3())
    return _CLIENT[0]


def fetch(client, files: dict[str, list[str]], directory: Path) -> dict[str, list[str]]:
    """The block's files as local copies, each read from storage once (name -> URIs: ``silver`` and each
    ``with`` relation -> local paths in the same order). Up to IO_THREADS files are read at a time: a DBW
    block is several yearly files, each with its dictionary file, and read one after the other their round
    trips were most of a small block's time (run 46767632398)."""
    jobs = []
    for name, uris in files.items():
        for number, uri in enumerate(uris):
            bucket, key = uri.removeprefix("s3://").split("/", 1)
            jobs.append((name, bucket, key, directory / f"{name}-{number:04d}.parquet"))

    def one(job: tuple[str, str, str, Path]) -> str:
        _, bucket, key, path = job
        bf.retry(lambda: client.download_file(bucket, key, str(path)), "silver_file")
        return str(path)

    if len(jobs) < 2:
        local = [one(job) for job in jobs]
    else:
        with ThreadPoolExecutor(max_workers=IO_THREADS) as pool:
            local = list(pool.map(one, jobs))  # in the order of ``jobs``
    out: dict[str, list[str]] = {name: [] for name in files}
    for job, path in zip(jobs, local, strict=True):
        out[job[0]].append(path)
    return out


def split_rows(work_dir: Path, memory: str) -> dict[str, int]:
    """The block's fact rows (rows.parquet, gold_observations.sql) checked and split: the grain both ways (series_key
    one to one with (indicator_sk, geography_sk, breakdown_sk): as many distinct pairs of the two as of each, so with
    series_key × date_key unique, checked by the projection, the key columns are unique too; a block that breaks it is
    rejected), then one file per table the rows go to (`fact_table`: a subject fact, or `observations`), each with
    that table's columns and sorted by FACT_SORT. A column that holds one value in the whole block (source_system,
    block_id, gold_block, source_sk always; often the version, the file digest, the unit) is written as that value
    after the sort instead of being carried through it: the same rows in the same order, and a sort of wide rows
    that spills to disk less. Returns table -> rows."""
    from warehouse import entity

    rows = str(work_dir / "rows.parquet").replace("'", "''")
    con = entity._connect(memory, str(work_dir))
    try:
        pairs, series, keys = con.execute(
            "select count(*), count(distinct series_key), count(distinct (indicator_sk, geography_sk, breakdown_sk)) "
            "from (select distinct series_key, indicator_sk, geography_sk, breakdown_sk "
            f"from read_parquet('{rows}'))"
        ).fetchone()
        if not pairs == series == keys:
            raise entity.EntityModelError(
                f"grain both ways: {series} series_key and {keys} (indicator_sk, geography_sk, breakdown_sk) "
                f"in {pairs} distinct pairs"
            )
        counts = dict(con.execute(f"select fact_table, count(*) from read_parquet('{rows}') group by 1").fetchall())
        kinds = dict(FACT_COLUMNS) | dict(TABLES["observations"]["columns"])
        candidates = [c for c, kind in kinds.items() if c not in FACT_SORT and kind in ("VARCHAR", "BIGINT")]
        checks = ", ".join(
            f"min({c}) is not distinct from max({c}) and count({c}) in (0, count(*)), min({c})" for c in candidates
        )
        found = con.execute(f"select {checks} from read_parquet('{rows}')").fetchone()
        constant = {}
        for i, column in enumerate(candidates):
            if found[2 * i]:
                value = found[2 * i + 1]
                if value is None:
                    literal = "null"
                elif kinds[column] == "BIGINT":
                    literal = str(int(value))
                else:
                    literal = "'" + str(value).replace("'", "''") + "'"
                constant[column] = f"cast({literal} as {kinds[column]}) as {column}"
        options = f"FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE {ROW_GROUP}"
        for target in sorted(counts):
            columns = [c for c, _ in (TABLES["observations"]["columns"] if target == "observations" else FACT_COLUMNS)]
            carried = [c for c in columns if c not in constant]
            path = str(work_dir / f"{target}.parquet").replace("'", "''")
            con.execute(
                f"COPY (SELECT {', '.join(constant.get(c, c) for c in columns)} FROM ("
                f"SELECT {', '.join(carried)} FROM read_parquet('{rows}') "
                f"WHERE fact_table = '{target}' ORDER BY {', '.join(FACT_SORT)})) TO '{path}' ({options})"
            )
    finally:
        con.close()
    return counts


def dataset_replacement(source: str, build: Path, memory: str, work_dir: Path) -> dict[str, str]:
    """What the models of DATASET_MODELS read in place of DATASET_MARK for this block: the source's declared
    expression, or the block's key `<source_system>:<block_id>` as a literal when the build stage holds one of each
    (as it does: measure_key begins with the source and the block); else nothing (the marked default stays)."""
    from warehouse import entity

    declared = SOURCES[source].get("breakdown_dataset")
    if declared:
        return {DATASET_MARK: f"({declared})"}
    path = str(build).replace("'", "''")
    con = entity._connect(memory, str(work_dir))
    try:
        found = con.execute(
            "select min(source_system), max(source_system), min(block_id), max(block_id), "
            f"count(*) filter (where source_system is null or block_id is null) from read_parquet('{path}')"
        ).fetchone()
    finally:
        con.close()
    if found[0] is None or found[2] is None or found[0] != found[1] or found[2] != found[3] or found[4]:
        return {}
    return {DATASET_MARK: "'" + f"{found[0]}:{found[2]}".replace("'", "''") + "'"}


def unplaced_rows(source: str, inputs: list[str], memory: str, temp_directory: str) -> dict[str, Any] | None:
    """For a block that built no row: its Silver rows with a value, those of them on a period the calendar cannot
    place, and the period kinds of these (SOURCES `unplaced`), in one query over the block's inputs. None when the
    source states no such rule."""
    from warehouse import entity

    rule = SOURCES[source].get("unplaced")
    if not rule:
        return None
    files = ", ".join("'" + str(path).replace("'", "''") + "'" for path in inputs)
    valued, unplaced = f"({rule['value']}) is not null", f"not coalesce({rule['placed']}, false)"
    kind = f"coalesce(cast({rule['kind']} as varchar), 'null')"
    con = entity._connect(memory, temp_directory)
    try:
        if any(str(path).startswith("s3://") for path in inputs):
            entity._remote(con)
        row = con.execute(
            f"select count(*) filter (where {valued}), count(*) filter (where {valued} and {unplaced}), "
            f"list(distinct {kind} order by {kind}) "
            f"filter (where {valued} and {unplaced}) from read_parquet([{files}])"
        ).fetchone()
    finally:
        con.close()
    return {"valued": row[0], "unplaced": row[1], "kinds": row[2] or []}


def ask_before_replace(source: str, work_dir: Path, inputs: list[str], facts: dict[str, int]) -> list[str]:
    """Asks the functions of before_replace about each table of values the block goes to; raises EntityModelError
    for a no, with CHECK_FAILED in front when a check broke off. Returns the notes as "<table>: <note>"."""
    if not places.functions("before_replace"):
        return []
    sources = inputs
    if any(str(path).startswith("s3://") for path in inputs):  # the clean files are read here, not by the SQL
        sources = fetch(worker_client(), {"silver": inputs}, work_dir)["silver"]
    notes: list[str] = []
    for name in facts:
        table = f"gold.{source}_observations" if name == "observations" else f"gold.{name}"
        ok, text = places.before_replace(table, work_dir / f"{name}.parquet", [Path(p) for p in sources])
        if not ok:
            broke_off = text.partition(":")[0].endswith(" failed")
            raise entity.EntityModelError((CHECK_FAILED if broke_off else "") + text)
        if text:
            notes.append(f"{table}: {text}")
    return notes


def leave_out(source: str, build: Path, work_dir: Path, out: dict[str, Any]) -> int:
    """Leaves out of the build step the series a reason names, then checks the periods of the rows that stay
    (left_out.py): sets out["left_out"] to the series left out by short name; returns the rows that stay."""
    kept = work_dir / "kept.parquet"
    out["left_out"] = left_out.take_out(build, kept, source)
    kept.replace(build)
    period = left_out.wrong_period(build)
    if period:
        raise entity.EntityModelError(period)
    path = str(build).replace("'", "''")
    return duckdb.sql(f"select count(*) from read_parquet('{path}')").fetchall()[0][0]


def excluded_by(source: str, out: dict[str, Any], rows: int) -> dict[str, Any]:
    """The result of a block of which no row stays: every series is left out by a reason (left_out.py)."""
    texts = left_out.reason_texts(source)
    reasons = "; ".join(texts[word] for word in out["left_out"])
    out.update(status="excluded", excluded_rows=rows, error=f"{EXCLUDED}{reasons}")
    return out


def known_keys(geography: str) -> dict[str, set[int]]:
    """The geography keys the run wrote (commit.py), as refusal() takes them; {} when there is no list yet."""
    if not geography:
        return {}
    quoted = geography.replace("'", "''")
    found = duckdb.sql(f"select geography_sk from read_parquet('{quoted}')").fetchall()
    return {"geography_sk": {row[0] for row in found}}


def finish_rows(work_dir: Path, geography: str) -> dict[str, Any]:
    """Refuses the block's finished rows (FACTS-005: the old block stays), else writes them with loaded_at; returns
    the counts and the notes of value_rule.complete()."""
    rows = work_dir / "rows.parquet"
    reason = value_rule.refusal(rows, known_keys(geography))
    if reason:
        raise entity.EntityModelError(reason)
    loaded = work_dir / "loaded.parquet"
    done = value_rule.complete(rows, loaded, value_rule.today())
    loaded.replace(rows)
    return done


def work(source: str, item: dict[str, Any], lookups: dict[str, str], memory: str, tmp_root: str, prefix: str) -> dict:
    """One block: build stage, the projections with their checks, upload. Runs in a worker process."""
    from ingestion.common import r2

    block = item["block"]
    out: dict[str, Any] = {"block": block, "recipe": item["recipe"], "silver_rows": item["rows"], "uris": {}}
    spec = SOURCES[source]
    work_dir = Path(tempfile.mkdtemp(prefix=f"gold-{source}-", dir=tmp_root))
    started = time.monotonic()
    calls_before = dict(r2.CATALOG_CALLS)
    waited = THROTTLE.waited  # this process's throttle waits so far: the block's share is reported
    phases: dict[str, float] = {}
    out["phases"] = phases
    try:
        client, bucket = worker_client(), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
        extra = item.get("with", {})
        if spec.get("local_input"):  # the Silver files (unless scanned) and the `with` files, read together
            local = fetch(client, {**({} if item.get("scan") else {"silver": item["paths"]}), **extra}, work_dir)
            extra = {relation: local[relation] for relation in extra}
        if item.get("scan"):
            inputs = scan_local(item["scan"], work_dir)
        else:
            inputs = local["silver"] if spec.get("local_input") else item["paths"]
        phases["read"] = time.monotonic() - started
        build = work_dir / "build.parquet"
        try:
            if item.get("missing"):
                raise entity.EntityModelError(
                    f"{len(item['missing'])} files of the block are missing, e.g. {item['missing'][:3]}"
                )
            built = entity.apply(
                build_stage(source, block),
                inputs,
                build,
                not_null=("measure_key", "geography_key", "date_key", "frequency", "breakdown_json", "is_total"),
                same_rows=False,
                lookups={**lookups, **extra},
                memory_limit=memory,
                temp_directory=str(work_dir),
                source_view="silver",
                row_group_size=ROW_GROUP,
                prepare=spec.get("prepare"),
            )
            kept_rows = leave_out(source, build, work_dir, out)  # series a reason names are left out first
            if not kept_rows and out["left_out"]:
                return excluded_by(source, out, built["rows"])
            if spec.get("not_loaded"):
                entity.apply(
                    spec["not_loaded"],
                    inputs,
                    work_dir / "not_loaded.parquet",
                    same_rows=False,
                    lookups={**lookups, **extra},
                    memory_limit=memory,
                    temp_directory=str(work_dir),
                    source_view="silver",
                    prepare=spec.get("prepare"),
                )
                counted = str(work_dir / "not_loaded.parquet").replace("'", "''")
                out["not_loaded"] = dict(
                    duckdb.sql(f"select reason, row_count from read_parquet('{counted}')").fetchall()
                )
            if built["rows"] == 0:
                unplaced = unplaced_rows(source, inputs, memory, str(work_dir))
                if unplaced and unplaced["valued"] and unplaced["unplaced"] == unplaced["valued"]:
                    phases["sql"] = time.monotonic() - started - phases["read"]
                    kinds = ", ".join(unplaced["kinds"])
                    out.update(
                        status="excluded",
                        excluded_rows=unplaced["valued"],
                        error=f"{EXCLUDED}every row with a value has a period the calendar cannot place "
                        f"(kind {kinds}): {unplaced['valued']} rows with a value",
                    )
                    return out
                detail = (
                    f" ({unplaced['valued']} rows with a value, {unplaced['unplaced']} of them on a period it cannot "
                    "place)"
                    if unplaced
                    else ""
                )
                raise entity.EntityModelError(EMPTY + detail)
            step_started = time.monotonic()
            dataset = dataset_replacement(source, build, memory, work_dir)  # the combination dimension's dataset
            combinations = work_dir / "combinations.parquet"  # the block's breakdowns (P3, #3649); not uploaded
            entity.apply(
                COMBINATIONS["model"],
                str(build),
                combinations,
                not_null=COMBINATIONS["not_null"],
                same_rows=False,
                unique_key=COMBINATIONS["unique_key"],
                reject_if=COMBINATIONS["reject_if"],
                lookups={name: lookups[name] for name in ("promotion", "qualifier")},
                memory_limit=memory,
                temp_directory=str(work_dir),
                source_view="build",
                row_group_size=ROW_GROUP,
                replace=dataset,
            )
            phases["breakdown"] = time.monotonic() - step_started
            relations = {"build": str(build), "combinations": str(combinations), **lookups}
            reports = {}
            # the block's fact rows last: they read its measures (the subject area routes each row)
            order = [n for n in TABLES if not TABLES[n].get("split")] + [n for n in TABLES if TABLES[n].get("split")]
            for name in order:
                table = TABLES[name]
                step_started = time.monotonic()
                source_view = table.get("input", "build")
                views = {r: relations[r] for r in table.get("relations", ())}
                prepare = dict(table.get("prepare", {}))
                if table.get("labels"):  # the source's names of its breakdowns, from its lookups and `with` files
                    views.update({**lookups, **extra})
                    prepare["breakdown_labels"] = spec.get("breakdown_labels", LABELS)
                target = work_dir / ("rows.parquet" if table.get("split") else f"{name}.parquet")
                reports[name] = entity.apply(
                    table["model"],
                    relations[source_view],
                    target,
                    not_null=table["not_null"],
                    same_rows=bool(table.get("split")),
                    unique_key=() if table.get("split") else table["unique_key"],
                    reject_if=table.get("reject_if", ""),
                    lookups=views,
                    memory_limit=memory,
                    temp_directory=str(work_dir),
                    source_view=source_view,
                    row_group_size=ROW_GROUP,
                    prepare=prepare or None,
                    replace=dataset if table["model"] in DATASET_MODELS else None,
                )
                relations[name] = str(target)
                if source_view == "combinations":
                    phases["breakdown"] += time.monotonic() - step_started
                out.setdefault("projection_seconds", {})[name] = round(time.monotonic() - step_started, 2)
            step_started = time.monotonic()
            out.update(finish_rows(work_dir, lookups.get("geography_keys", "")))  # FACTS-005, before the split
            facts = split_rows(work_dir, memory)  # grain both ways, then one sorted file per table
            out["notes"] += ask_before_replace(source, work_dir, inputs, facts)  # the functions of before_replace
            phases["split"] = time.monotonic() - step_started
        except entity.EntityModelError as exc:  # verdict on the block under this recipe
            phases["sql"] = time.monotonic() - started - phases["read"]
            out.update(status="failed" if str(exc).startswith(CHECK_FAILED) else "rejected", error=str(exc)[:1000])
            return out
        phases["sql"] = time.monotonic() - started - phases["read"]
        names = [n for n in TABLES if not TABLES[n].get("split")]
        quoted = {name: str(work_dir / f"{name}.parquet").replace("'", "''") for name in (*names, "combinations")}
        con = entity._connect(memory, str(work_dir))
        try:
            pairs = con.execute(
                f"select geography_source_code, geography_key from read_parquet('{quoted['geography']}')"
            ).fetchall()
            members = con.execute(
                "select dimension_id, code, promoted_to, conformed_key, match_type "
                f"from read_parquet('{quoted['breakdown_member']}')"
            ).fetchall()
            # series by the age and sex match of their breakdown, for the run summary (#3649: Eurostat check C)
            matched = con.execute(
                f"select c.age_match, c.sex_match, count(*) from read_parquet('{quoted['series']}') as s "
                f"inner join read_parquet('{quoted['combinations']}') as c using (breakdown_sk) group by all"
            ).fetchall()
            assigned = con.execute(
                f"select measure_key, {', '.join(ASSIGNED)} from read_parquet('{quoted['measures']}')"
            ).fetchall()
        finally:
            con.close()
        for dimension, index in (("age", 0), ("sex", 1)):
            counted: dict[str, int] = {}
            for row in matched:
                counted[row[index]] = counted.get(row[index], 0) + row[2]
            out[f"series_by_{dimension}_match"] = counted
        out["combinations"] = reports["breakdown"]["rows"]
        recipe = (
            f"{item['recipe']}.{geography_digest(pairs)}.{promotion_pairs_digest(members)}"
            f".{assignment_pairs_digest(assigned)}"
        )

        def put(name: str) -> str:
            path = work_dir / f"{name}.parquet"
            content = sha256(path.read_bytes()).hexdigest()[:16]
            key = f"{prefix}{source}/{name}/{block}/{recipe}.{content}.parquet"
            return upload_new(client, bucket, key, path, recipe)

        # the files at once: each is a check, an upload and a verification, and no table points to any of
        # them until the run commits, so the order of the uploads does not matter. A table that may be empty gets no
        # file for a block without rows (its partition value comes from the rows): the block holds none there. The
        # observations file is the split's (rows no subject fact takes); each subject fact gets its own file.
        rows_of = {name: reports[name]["rows"] for name in names} | {"observations": facts.pop("observations", 0)}
        written = [name for name in TABLES if rows_of[name] or not TABLES[name].get("may_be_empty")]
        written += [name for name in facts]
        with ThreadPoolExecutor(max_workers=IO_THREADS) as pool:
            uris = dict(zip(written, pool.map(put, written), strict=True))
        out["uris"] = {name: uris.get(name) for name in TABLES}
        out["fact_uris"] = {name: uris[name] for name in facts}
        out["fact_rows"] = facts
        phases["write"] = time.monotonic() - started - phases["read"] - phases["sql"]
        out.update(
            status="ok",
            rows=reports["observations"]["rows"],
            rows_in_facts=sum(facts.values()),
            series=reports["series"]["rows"],
            measures=reports["measures"]["rows"],
            bytes=sum((work_dir / f"{name}.parquet").stat().st_size for name in written),
        )
        return out
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        out["seconds"] = round(time.monotonic() - started, 1)
        phases["throttle_wait"] = THROTTLE.waited - waited
        # this worker's catalog requests (scan_local), added to the parent's count by worker_catalog_calls (#3695)
        out["catalog_calls"], out["pid"] = r2.catalog_calls_since(calls_before), os.getpid()


def worker_catalog_calls(result: dict[str, Any]) -> None:
    """Add a worker process's catalog requests to this process's count (the activity's annotation and budget)."""
    from ingestion.common import r2

    if result.get("pid") not in (None, os.getpid()):
        r2.add_catalog_calls(result.get("catalog_calls") or {})
