#!/usr/bin/env python3
"""Gold observations of a big source, one block at a time (docs/gold-coverage.md, owner direction O36).

Every loaded Silver block of the source (Eurostat: a dataset; GUS BDL: a subgroup; a source whose Silver
is dbt tables: a table) is put into Gold by rule, without an activation list: the block's Silver files go
through the source's build stage
(warehouse/entity/gold_<source>_*.sql, the common observation shape) and projections shared
by all sources (gold_observations.sql, gold_series.sql, gold_measures.sql, gold_geography.sql, and the source
combination dimension of the block, gold_breakdown*.sql: Gold redesign P3, #3649). Gold holds exactly one
file per block in each table, as Silver does (design #875):

  04_gold/<source>/<table>/<block>/<recipe>.<content>.parquet   gold.<source>_observations | _series |
                                                                  _measures | _geography | _breakdown |
                                                                  _breakdown_slot | _breakdown_member
  04_gold/<source>/<fact>/<block>/<recipe>.<content>.parquet    gold.fact_<subject_area>_<frequency>

Subject facts (Gold redesign P4, #3665, choice 4): the block's rows take the fact projection (FACT_COLUMNS: the
natural keys, the surrogate keys poc_sk computes in dbt, gold_block = rule:<source>:<block>), sorted by FACT_SORT.
The rows of a measure whose subject area is statistical (seeds/subject_area.csv; the domain of its longest
seed_rows/indicator_subject pattern) and whose frequency has a fact (ops/gold_shape.yaml) go to
gold.fact_<subject_area>_<frequency>, partition gold_block; the others stay in gold.<source>_observations. The block's
_measures row says why (domain_key, subject_area, additivity and its basis, as dim_indicator decides them), and the
pairs measure -> those four values enter the recipe, so a changed list rebuilds the blocks it touches (and moves their
rows between facts: a block's partition is emptied in a fact that no longer holds it). Tables written before P4 are
evolved (columns appended, null in older files).

``<content>`` is a digest of the file's own bytes, so an upload never replaces an object: a key a table
holds is never rewritten (a rebuild after an interrupted run writes new keys), and an existing key
with other bytes stops the run. ``<recipe>`` names what the file was made from: the block's Silver
files (their names carry the Landing SHA-256 and the Silver model), the Gold SQL, and the mapping of
the geography codes and the promoted breakdown codes the block holds. A block is rebuilt only when its recipe
changed: a new source version rebuilds that block, a changed rule rebuilds every block, a changed row of
gold_stage.map_geography rebuilds the blocks that hold that code (gold.<source>_geography lists each block's codes),
a changed row of gold_stage.map_sex or map_age the blocks that hold that code (gold.<source>_breakdown_member), and a
block that left Silver leaves Gold. What Gold holds is read from the tables' file lists; data is read
only to find the blocks a changed map touches. The tables are committed separately (the subject facts
and the other tables side by side, _measures last); a block counts as built only when all of them hold
the same recipe, so a run that stops between the commits rebuilds the block next time. A
gold.<source>_series table written before P3 keeps its JSON columns (LEGACY_COLUMNS, null in the files
written since) until P3 PR 5 drops them.

Limits of a run (decision D35; these replace the #822 row ceilings, which are for dbt models): the
time budget; a block estimated to need more than the time left waits for a run with enough; at most
MAX_REMOVE_SHARE of the blocks held may be removed in one run, so a partial Silver listing cannot empty
Gold (above it nothing is removed and the run fails).

The grain is checked on every block before it is accepted: one row per series_key × date_key, and one breakdown_sk
per breakdown text of each dataset of the block (gold_breakdown_combinations.sql; the dataset is the block, or a finer
part of it the source declares, DATASET_MARK), so the combination key is as fine as series_key.
measure_key begins with the source and the block, so a duplicate can only occur inside one block
and the per-block check covers the whole table. A block that breaks the grain or yields no rows is
rejected (gold.observations_rejected, keyed by its recipe and the geography map) and never loaded in
part; the block keeps the version Gold already holds, if any, and stays listed as rejected. A block
without rows whose every row with a value sits on a period the calendar cannot place is recorded there
too, under the same key, as an explained exclusion (error `excluded: `, #3689), reported apart. A block
that fails for another reason (storage, memory) is tried once more alone with the full memory limit,
then reported and retried by the next run. Work runs in parallel processes; finished blocks are committed in chunks,
so a run that stops resumes where it stopped. Prints one JSON result line, with the series of the built blocks by the
age and sex match of their breakdown (exact, broader, narrower, partial, unmapped, conflict; none: no such slot), and
where the commits' time went: per table, seconds by phase of entity_tables.replace in total and per commit, the data
files added and deleted and the manifests held (commit_phases, also in notices of their own: #3687).

Load order (owner decision O43): blocks that hold Polish regions, then blocks that hold Poland, another
country or an aggregate such as the EU, then the rest; smaller blocks first within a group. The group of a
waiting block comes from the geography codes of its Silver files (one column, read once per run for the
blocks to build): the structure messages Eurostat publishes name one GEO code list for all datasets, not
the codes of each. A block whose group nothing decided (no geography column, as GUS DBW, or not read in time) is
ordered with the countries and reported under "group not read", never as countries.

The Pipeline activity ``gold.observations`` (run.py) calls ``activity``: a run that reaches its time budget
ends green with a warning and the next run continues; a run without a filter only continues a load (Gold
already holds a block of the source), so the first load of a source is started by hand, with a filter.
Every run ends with a coverage annotation: series in Gold over loaded series.
"""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from datetime import UTC, datetime
from fnmatch import fnmatchcase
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
from ingestion.common.r2 import THROTTLE, catalog, req, s3
from ingestion.common.report import annotate
from warehouse.observations_parts.blocks import (
    ENTITY,
    MAP_DIGEST,
    ROW_GROUP,
    ensure_fact,
    ensure_table,
    fact_frequencies,
    fact_state,
    fact_tables,
    gold_block,
    load_order,
    load_swapped,
    recipe_of_file,
    remapped_blocks,
    scan_local,
    silver_blocks,
    statistical_subjects,
    table_ids,
    without_geography,
)
from warehouse.observations_parts.blocks import dbt_table_files as dbt_table_files
from warehouse.observations_parts.blocks import fact_names as fact_names
from warehouse.observations_parts.blocks import table_rows as table_rows
from warehouse.observations_parts.settings import (
    ASSIGNMENT,
    COMBINATIONS,
    EMPTY,
    FACT_COLUMNS,
    FACT_PARTITION,
    FACT_SORT,
    SOURCES,
    TABLES,
)

MODELS = Path(__file__).parent / "entity"

REJECTED = ("gold", "observations_rejected")

COMMIT_EVERY = 200  # blocks

COMMIT_SECONDS = 600

BIG_ROWS = 50_000_000  # blocks with more Silver rows are built alone, with the full memory limit

MAX_REMOVE_SHARE = 0.05  # of the blocks Gold holds; at least MIN_REMOVABLE may always go

MIN_REMOVABLE = 10

# A block built alone is started only when its estimate fits the time left. Silver bytes, not rows: rows
# count empty cells, which cost little (AVIA_TF_ACA: 3,633 M Silver rows, 241 MB, built in 26 min;
# AVIA_TF_ACC: 92 MB in 13 min; Dev runs 43268232691, 43202733905). 6 MB a minute is below both.
SERIAL_BYTES_PER_MINUTE = 6_000_000

# Storage requests of one block sent at once (downloads of its files, uploads of its four Gold files). With
# 3 workers at most 12 requests are open at once.
IO_THREADS = 4

COMMIT_THREADS = 4  # tables committed side by side (the subject facts and the per-block tables before measures)

# Load order (O43). Areas of dim_geography below the country level carry a prefix; the Polish ones are
# TERC: (voivodeship and below), BDL: (podregion) and NUTS:PL (makroregion, region).
GROUPS = ("Polish regions", "countries and aggregates", "other")

NOT_READ = "group not read"  # reported apart: ordered with group 1, but no geography decided it

PROBE_SHARE = 0.1  # of the run's time budget; blocks not read in that time are ordered as group 2

ASSIGNMENT_DIGEST = "zohelo.assignment_digest"  # on gold.<source>_measures, as MAP_DIGEST on _geography

# The dataset of the combination dimension (docs/model.md "Source-specific dimensions on subject facts", rule 1): the
# block, or a finer part of it a source declares (SOURCES `breakdown_dataset`: an expression over the build stage's
# columns, constant within a series, whose value starts with `<source_system>:<block_id>:`; checked per combination,
# bad_dataset). The models that read it hold the marked default; work() puts the declared expression in its place, or,
# for a source that declares none, the block's key as a literal (one value per block: no text built per row).
DATASET_MARK = "/* breakdown_dataset */ source_system || ':' || block_id"

DATASET_MODELS = (COMBINATIONS["model"], "gold_series", "gold_observations")

LABELS = "gold_breakdown_labels"  # a source without a code list of its breakdowns (SOURCES `breakdown_labels`)

# Promotion maps (D50 rule 5): the conformed dimension -> its gold_stage map and key column. A map row is keyed by
# source_system, source_dimension (the breakdown's dimension id; a source with SOURCES `map_scope: block` writes
# `<block>:<dimension>`) and source_code; only `exact` rows put the key on gold.<source>_breakdown.
PROMOTIONS = {"sex": ("gold_stage", "map_sex", "sex_key"), "age": ("gold_stage", "map_age", "age_key")}

# Pairs that make an exact promotion of another dimension inexact in the combinations that hold them: source ->
# (dimension id, code, promoted dimension, match type). Eurostat agedef=REACH counts the age reached during the year,
# while the exact map_age rows read the code as completed age (#3649, PR 2 review).
QUALIFIERS: dict[str, tuple[tuple[str, str, str, str], ...]] = {"eurostat": (("agedef", "REACH", "age", "partial"),)}

PROMOTION_DIGEST = "zohelo.promotion_map_digest"  # on gold.<source>_breakdown_member, as MAP_DIGEST on _geography

# A block that builds no row because every Silver row with a value sits on a period the calendar cannot place
# (gold-coverage decisions 6 and 10; #3689: Eurostat NAP `9999`) is recorded in the rejected table, keyed like a
# rejection (a new Silver version, rule or map retries it), with an error that starts with EXCLUDED: an explained
# exclusion, reported apart from the rejections. Its row count ends the error (EXCLUDED_ROWS).
EXCLUDED = "excluded: "

EXCLUDED_ROWS = re.compile(r"(\d+) rows with a value$")


def export_assignment(source: str, directory: Path) -> tuple[dict[str, str], str]:
    """The source's rows of the lists that decide a measure's subject area and additivity (gold_measure_assignment.sql)
    and the routing lists (statistical subject areas, fact frequency words), as local Parquet files read by the
    block's measures and fact rows; and their digest (a rejection holds for these lists only). Read from the
    repository (warehouse/seed_rows.py), the same files the dbt build reads into gold.indicator_subject etc."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from warehouse import seed_rows

    def own(name: str, columns: tuple[str, ...]) -> list[tuple]:
        return sorted(
            tuple(r.get(c) or "" for c in columns) for r in seed_rows.rows(name) if r.get("source_system") == source
        )

    tables = {
        "subject_rows": (
            ("measure_key_pattern", "domain_key"),
            own("indicator_subject", ("measure_key_pattern", "domain_key")),
        ),
        "domains": (
            ("domain_key", "subject_area"),
            sorted((r["domain_key"], r.get("subject_area") or "") for r in seed_rows.rows("domain")),
        ),
        "additivity_rows": (
            ("measure_key_pattern", "additivity"),
            own("indicator_additivity", ("measure_key_pattern", "additivity")),
        ),
        "unit_rows": (
            ("unit_code", "measure_key_pattern", "unit_key"),
            own("unit_map", ("unit_code", "measure_key_pattern", "unit_key")),
        ),
        "units": (
            ("unit_key", "is_rate"),
            sorted((r["unit_key"], r.get("is_rate") or "") for r in seed_rows.rows("unit")),
        ),
        "subject_areas": (("subject_area",), [(s,) for s in statistical_subjects()]),
        "fact_frequency": (("frequency", "word"), sorted(fact_frequencies().items())),
    }
    paths = {}
    for name, (columns, rows) in tables.items():
        paths[name] = str(directory / f"{name}.parquet")
        data = {c: pa.array([r[i] for r in rows], pa.string()) for i, c in enumerate(columns)}
        pq.write_table(pa.table(data), paths[name])
    text = json.dumps({name: rows for name, (_, rows) in sorted(tables.items())})
    return paths, sha256(text.encode()).hexdigest()[:16]


ASSIGNED = ("domain_key", "subject_area", "additivity", "additivity_basis")


def assignment_pairs_digest(rows: list[tuple]) -> str:
    """Digest of a block's measures and what the lists assign them (measure_key and ASSIGNED: the rows of
    gold.<source>_measures that assignment_remapped compares with the lists)."""
    return sha256(json.dumps(sorted([v or "" for v in r] for r in rows)).encode()).hexdigest()[:8]


def assignment_remapped(table, paths: dict[str, str], digest: str, memory: str = "2GB") -> set[str]:
    """Blocks holding a measure whose subject area, domain or additivity differs from what the lists say now
    (gold.<source>_measures against gold_measure_assignment.sql over the same measures). The table's rows are read
    only when the lists changed since they were last checked (table property ASSIGNMENT_DIGEST); a table written
    before the columns existed holds them as null, so each of its blocks differs."""
    if table is None or table.properties.get(ASSIGNMENT_DIGEST) == digest or table.current_snapshot() is None:
        return set()
    held_columns = {f.name for f in table.schema().fields}
    fields = ("block_id", "measure_key", "unit_key", *ASSIGNED)
    if not set(fields) <= held_columns:
        return set(et.state(table, ENTITY))
    import duckdb

    held = table.scan(selected_fields=fields).to_arrow()
    con = duckdb.connect()
    try:
        con.execute(f"SET memory_limit = '{memory}'")
        con.register("held", held)
        for name, path in paths.items():
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.replace(chr(39), '')}')")
        con.execute("CREATE VIEW build AS SELECT measure_key, unit_key AS unit_code FROM held")
        sql = (MODELS / f"{ASSIGNMENT}.sql").read_text(encoding="utf-8")
        on = " or ".join(f"h.{c} is distinct from a.{c}" for c in ASSIGNED)
        rows = con.execute(
            f"with a as ({sql}) select distinct h.block_id from held as h left join a using (measure_key) where {on}"
        ).fetchall()
    finally:
        con.close()
    return {r[0] for r in rows}


def export_lookups(cat, source: str, directory: Path) -> tuple[dict[str, str], dict[str, str]]:
    """The source's lookup tables as local Parquet files (read once per run), and its geography map
    (source code -> geography_key)."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    spec = SOURCES[source]
    paths, geo_map = {}, {}
    for name, (namespace, table, columns, only_source) in spec["lookups"].items():
        data = bf.retry(lambda n=namespace, t=table, c=columns: cat.load_table((n, t)).scan(selected_fields=c), name)
        data = data.to_arrow()
        if only_source:
            column, value = only_source if isinstance(only_source, tuple) else ("source_system", only_source)
            data = data.filter(pc.equal(data.column(column), value)).drop_columns([column])
        if name in spec["keyed_by"]:
            codes, keys = data.column("source_code").to_pylist(), data.column("geography_key").to_pylist()
            geo_map = dict(zip(codes, keys, strict=True))
        paths[name] = str(directory / f"{name}.parquet")
        pq.write_table(data, paths[name])
    if spec.get("map_model"):
        import duckdb

        con = duckdb.connect()
        try:
            for name, path in paths.items():
                con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path.replace(chr(39), '')}')")
            for name, model in spec.get("map_views", {}).items():
                con.execute(f"CREATE VIEW {name} AS\n" + (MODELS / f"{model}.sql").read_text(encoding="utf-8"))
            data = con.sql((MODELS / f"{spec['map_model']}.sql").read_text(encoding="utf-8")).to_arrow_table()
        finally:
            con.close()
        codes, keys = data.column("source_code").to_pylist(), data.column("geography_key").to_pylist()
        geo_map = dict(zip(codes, keys, strict=True))
        if len(geo_map) != len(codes):  # two rows for one code would repeat every row of that unit
            raise RuntimeError(
                f"{source}: {spec['map_model']} gives {len(codes) - len(geo_map)} codes more than one area"
            )
        for name in spec["keyed_by"]:
            paths[name] = str(directory / f"{name}.by_rule.parquet")
            pq.write_table(data, paths[name])
    return paths, geo_map


def export_promotion(cat, source: str, directory: Path) -> tuple[dict[str, str], dict[str, Any]]:
    """The source's rows of the promotion maps (PROMOTIONS) and its qualifier pairs (QUALIFIERS) as the local
    lookups ``promotion`` and ``qualifier``, and the same rows for the changed-map check (``promotion_remapped``):
    {"rows": {(block or None, dimension_id, code): (promoted_to, conformed_key, match_type)}, "dimensions":
    {(block or None, dimension_id): promoted_to}, "qualifiers": {(dimension_id, code): (promoted_to, match_type)},
    "scoped": bool, "digest": str}. A code listed twice, or a dimension promoted to two dimensions, stops the run:
    either would repeat the block's pairs."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    scoped = SOURCES[source].get("map_scope") == "block"
    rows: dict[tuple[str | None, str, str], tuple[str, str, str]] = {}
    dimensions: dict[tuple[str | None, str], str] = {}
    for promoted_to, (namespace, table, key) in PROMOTIONS.items():
        fields = ("source_system", "source_dimension", "source_code", key, "match_type")
        data = bf.retry(lambda n=namespace, t=table, f=fields: load_swapped(cat, (n, t)).scan(selected_fields=f), table)
        data = data.to_arrow()
        for system, dimension, code, value, match in zip(*(data.column(f).to_pylist() for f in fields), strict=True):
            if system != source or dimension is None or code is None:
                continue
            block = None
            if scoped:
                if ":" not in dimension:
                    raise ValueError(f"{source}: {table} names dimension {dimension!r}, not <block>:<dimension>")
                block, dimension = dimension.split(":", 1)
            if dimensions.setdefault((block, dimension), promoted_to) != promoted_to:
                raise ValueError(f"{source}: dimension {dimension!r} is in two promotion maps")
            if (block, dimension, code) in rows:
                raise ValueError(f"{source}: {table} lists {dimension!r} {code!r} twice")
            rows[(block, dimension, code)] = (promoted_to, value, match)
    qualifiers = {(d, c): (to, match) for d, c, to, match in QUALIFIERS.get(source, ())}
    paths = {"promotion": str(directory / "promotion.parquet"), "qualifier": str(directory / "qualifier.parquet")}
    promoted = [(to, block, d, c, value, match) for (block, d, c), (to, value, match) in rows.items()]
    qualifying = [(d, c, to, match) for (d, c), (to, match) in qualifiers.items()]
    for path, names, listed_rows in (
        (
            paths["promotion"],
            ("promoted_to", "map_block", "dimension_id", "code", "conformed_key", "match_type"),
            promoted,
        ),
        (paths["qualifier"], ("dimension_id", "code", "promoted_to", "match_type"), qualifying),
    ):
        table = {name: pa.array([r[i] for r in listed_rows], pa.string()) for i, name in enumerate(names)}
        pq.write_table(pa.table(table), path)
    listed = sorted([[b or "", d, c, *(v or "" for v in value)] for (b, d, c), value in rows.items()])
    text = json.dumps({"rows": listed, "qualifiers": sorted([*k, *v] for k, v in qualifiers.items())})
    digest = sha256(text.encode()).hexdigest()[:16]
    return paths, {"rows": rows, "dimensions": dimensions, "qualifiers": qualifiers, "scoped": scoped, "digest": digest}


def promotion_remapped(table, promotion: dict[str, Any]) -> tuple[set[str], str]:
    """Blocks holding a breakdown code whose promotion differs from the maps now (gold.<source>_breakdown_member:
    promoted_to, conformed_key, match_type), and the maps' digest. The table's rows are read only when the maps
    changed since they were last checked (table property PROMOTION_DIGEST), as for the geography map."""
    digest = promotion["digest"]
    if table is None or table.properties.get(PROMOTION_DIGEST) == digest or table.current_snapshot() is None:
        return set(), digest
    fields = ("block_id", "dataset_key", "dimension_id", "code", "promoted_to", "conformed_key", "match_type")
    held = table.scan(selected_fields=fields).to_arrow()
    members = list(zip(*(held.column(f).to_pylist() for f in fields), strict=True))
    # (block, dataset) -> promoted dimension -> match type its qualifier pair sets (a qualifier holds in its dataset)
    qualified: dict[tuple[str, str], dict[str, str]] = {}
    for block, dataset, dimension, code, *_ in members:
        if (dimension, code) in promotion["qualifiers"]:
            to, match = promotion["qualifiers"][(dimension, code)]
            qualified.setdefault((block, dataset), {})[to] = match
    changed = set()
    for block, dataset, dimension, code, *now in members:
        scope = block if promotion["scoped"] else None
        to = promotion["dimensions"].get((scope, dimension))
        key, match = promotion["rows"].get((scope, dimension, code), (None, None, None))[1:] if to else (None, None)
        if match == "exact" and key != "_T" and to in qualified.get((block, dataset), {}):
            match = qualified[(block, dataset)][to]
        if [to, key, match] != now:
            changed.add(block)
    return changed, digest


def load_ranks(source: str, lookups: dict[str, str]) -> dict[str, int]:
    """Block -> its place in the load order (decision O43), from the lookup the source names: the rank
    of the highest value the block has in the rank column (ranks: ascending (upper bound, rank) pairs).
    Empty for a source without such a lookup; a block the lookup does not know is built with the last group."""
    import pyarrow.parquet as pq

    order = SOURCES[source].get("load_order")
    if not order:
        return {}
    lookup, block_column, rank_column, ranks = order
    data = pq.read_table(lookups[lookup], columns=[block_column, rank_column])
    highest: dict[str, int] = {}
    for block, value in zip(data.column(block_column).to_pylist(), data.column(rank_column).to_pylist(), strict=True):
        if block is not None and value is not None:
            highest[block] = max(highest.get(block, value), value)
    return {
        SOURCES[source]["block_of"](str(block)): next((rank for bound, rank in ranks if value <= bound), ranks[-1][1])
        for block, value in highest.items()
    }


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


def model_digest(source: str) -> str:
    """Digest of the Gold SQL of the source: with the Silver files and the block's geography mapping it
    decides a block's Gold files."""
    digest = sha256()
    spec = SOURCES[source]
    stages = sorted(set(build_stages(source).values()))
    rules = (spec.get("map_model"), *spec.get("map_views", {}).values(), *spec.get("prepare", {}).values(), *stages)
    projections = (
        COMBINATIONS["model"],
        spec.get("breakdown_labels", LABELS),
        ASSIGNMENT,
        *(t["model"] for t in TABLES.values()),
    )
    for model in (*(m for m in rules if m), *projections):
        digest.update((MODELS / f"{model}.sql").read_bytes())
    if spec.get("breakdown_dataset"):  # the source's dataset expression is part of its rule
        digest.update(spec["breakdown_dataset"].encode())
    # the subject facts' frequency words, columns and order (P4, #3665), and which subject areas are statistical (a
    # row goes to a subject fact only for those; a measure's own subject enters through the assignment pairs)
    digest.update(
        json.dumps([sorted(fact_frequencies().items()), FACT_COLUMNS, FACT_SORT, statistical_subjects()]).encode()
    )
    return digest.hexdigest()[:12]


def matches(only: set[str] | None, block: str) -> bool:
    """Whether a block is in the run's filter: block ids or globs, compared in upper case; no filter = all."""
    return only is None or any(fnmatchcase(block.upper(), pattern) for pattern in only)


def blocks_in_gold(cat, source: str, namespace: str = "gold") -> int:
    """Blocks the source's measures table holds (every built block has measures; its rows may all be in subject
    facts, P4); 0 when the table does not exist. Reads metadata only."""
    from pyiceberg.exceptions import NoSuchTableError

    try:
        table = bf.retry(lambda: cat.load_table(table_ids(source, namespace)["measures"]), "measures")
    except NoSuchTableError:
        return 0
    return len(et.state(table, ENTITY))


def coverage(
    source: str,
    p: dict,
    built: list[dict[str, Any]],
    removed: set[str],
    excluded_now: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Series in Gold over loaded series, after a run (docs/gold-coverage.md, decision 10), from the tables'
    file lists as the plan read them plus the run's own results; no data is read.

    A block in Gold holds every loaded series that no stated rule excludes (it is accepted whole), so its
    loaded series are its Gold series: the row count of its file in gold.<source>_series. The loaded series
    of a block that waits or is rejected are not known before its first build; they are estimated from its
    Silver rows at the series-per-Silver-row ratio of the blocks in Gold, and the result says so.

    A block not in Gold that is an explained exclusion (EXCLUDED: recorded earlier, ``p["excluded"]``, or by this
    run, ``excluded_now``; block -> its Silver rows with a value) loads no series: it is counted apart, with those
    rows, and left out of the blocks not in Gold, the estimate and the Silver row share."""
    series = dict(p["series_held"])
    for block in removed:
        series.pop(block, None)
    for result in built:
        series[result["block"]] = result["series"]
    silver_rows = p["silver_rows"]
    excluded = {
        block: rows
        for block, rows in {**p.get("excluded", {}), **(excluded_now or {})}.items()
        if block in silver_rows and block not in series
    }
    in_gold = sum(series.values())
    rows_in_gold = sum(silver_rows.get(block, 0) for block in series)
    rows_waiting = sum(rows for block, rows in silver_rows.items() if block not in series and block not in excluded)
    waiting = sum(1 for block in silver_rows if block not in series and block not in excluded)
    estimate = round(in_gold / rows_in_gold * rows_waiting) if rows_in_gold and rows_waiting else 0
    out = {
        "blocks_in_gold": len(series),
        "blocks_in_silver": len(silver_rows),
        "blocks_not_in_gold": waiting,
        "blocks_excluded": len(excluded),  # explained exclusions, not in blocks_not_in_gold
        "excluded_rows": sum(excluded.values()),  # their Silver rows with a value
        "series_in_gold": in_gold,
        "loaded_series": in_gold + estimate,
        "loaded_series_estimated": estimate,  # of the blocks not in Gold; 0 = the number is exact
        "coverage_pct": round(100 * in_gold / (in_gold + estimate), 2) if in_gold + estimate else 0.0,
        "silver_rows_in_gold_blocks_pct": round(100 * rows_in_gold / (rows_in_gold + rows_waiting), 2)
        if rows_in_gold + rows_waiting
        else 0.0,
    }
    if waiting and not rows_in_gold:
        out["coverage_pct"] = 0.0
    return out


def plan(
    cat,
    source: str,
    digest: str,
    geo_map: dict[str, str],
    namespace: str,
    rejected_id: tuple[str, str],
    only: set[str] | None,
    create: bool = True,
    promotion: dict[str, Any] | None = None,
    assignment: dict[str, Any] | None = None,
) -> dict:
    """What each block needs, from the tables' file lists: build (new Silver files, new rule, a changed
    mapping of one of its geography or promoted breakdown codes, a changed subject area or additivity of one of its
    measures), or removal (the block left Silver). The subject facts the source's blocks are in count as tables of
    the block (P4). ``assignment``: {"paths", "digest"} of export_assignment.
    ``create=False`` (checks): reads only, never creates a table; a table that does not exist yet holds no block."""
    from pyiceberg.exceptions import NoSuchTableError

    listed = silver_blocks(cat, source)
    if not listed:
        raise RuntimeError(f"{source}: the Silver table lists no blocks; nothing is built or removed")
    blocks = {b: v for b, v in listed.items() if matches(only, b)}
    ids = table_ids(source, namespace)
    states, tables = {}, {}
    for name, table_id in ids.items():
        if create:
            tables[name] = ensure_table(cat, name, table_id)
        else:
            try:
                tables[name] = bf.retry(lambda t=table_id: cat.load_table(t), name)
            except NoSuchTableError:
                tables[name] = None
        states[name] = et.state(tables[name], ENTITY) if tables[name] is not None else {}
    if tables["geography"] is None:
        remapped, map_digest = set(), sha256(json.dumps(sorted(geo_map.items())).encode()).hexdigest()[:16]
    else:
        remapped, map_digest = remapped_blocks(tables["geography"], geo_map, SOURCES[source].get("map_code"))
    promotion = promotion or {"digest": "", "rows": {}, "dimensions": {}, "qualifiers": {}, "scoped": False}
    promoted, promotion_digest = promotion_remapped(tables["breakdown_member"], promotion)
    assignment = assignment or {"paths": {}, "digest": ""}
    assigned = (
        assignment_remapped(tables["measures"], assignment["paths"], assignment["digest"])
        if assignment["paths"]
        else set()
    )
    maps_digest = f"{map_digest}.{promotion_digest}.{assignment['digest']}"  # a rejection holds for these maps only
    # the subject facts that exist, and the source's blocks in each (rule:<source>:<block>)
    facts = fact_tables(cat, namespace)
    fact_states = {name: fact_state(table, source) for name, table in facts.items()}
    refused = bf.retry(lambda: bf.rejected_hash_errors(cat, rejected_id), "rejected")
    # a block that built no row before exclusions were told apart (#3689) is checked once more, where the source
    # states its periods (SOURCES `unplaced`): the check then records an exclusion or a rejection that says why
    recheck = bool(SOURCES[source].get("unplaced"))
    todo, rejected, complete = [], [], []
    excluded: dict[str, int] = {}  # block -> its Silver rows with a value, none on a period the calendar places
    for block, item in sorted(blocks.items()):
        recipe = f"{item['silver_recipe']}.{digest}"  # the worker adds the block's geography and promotion digests
        error = refused.get(f"{source}:{block}:{recipe}.{maps_digest}")  # a fixed map retries the block
        if error is not None and error.startswith(EXCLUDED):
            found = EXCLUDED_ROWS.search(error)
            excluded[block] = int(found.group(1)) if found else 0
            continue
        if error is not None and not (recheck and error == EMPTY):
            rejected.append(block)
            continue
        held = [{recipe_of_file(p) for p in states[name].get(block, {}).get("paths", [])} for name in ids]
        # a table that may be empty and holds no file of the block counts as holding the recipe (they are committed
        # first, and measures, never empty, last: a block counts as built only when measures holds its recipe)
        held = [h for name, h in zip(ids, held, strict=True) if h or not TABLES[name].get("may_be_empty")]
        held += [{recipe_of_file(p) for p in state[block]["paths"]} for state in fact_states.values() if block in state]
        current = len(held[0]) == 1 and all(h == held[0] for h in held) and next(iter(held[0])).startswith(recipe + ".")
        if current and block not in remapped and block not in promoted and block not in assigned:
            complete.append(block)
        else:
            todo.append({"block": block, "recipe": recipe, **item})
    held_blocks = set().union(*(set(state) for state in [*states.values(), *fact_states.values()]))
    # a block leaves Gold only when it left Silver; a rejected new version keeps the version Gold holds
    gone = sorted(b for b in held_blocks if b not in listed and matches(only, b))
    # for the coverage annotation: a block is in Gold when the measures table (committed last) holds it
    series_held = {b: states["series"].get(b, {}).get("rows", 0) for b in states["measures"]}
    return {
        "blocks": len(blocks),
        "series_held": series_held,
        "silver_rows": {b: v["rows"] for b, v in listed.items()},
        "todo": todo,
        "rejected": rejected,
        "excluded": excluded,
        "complete": complete,
        "gone": gone,
        "held": len(held_blocks),
        "remapped": len(remapped & set(blocks)),
        "remapped_promotion": len(promoted & set(blocks)),
        "remapped_assignment": len(assigned & set(blocks)),
        "assignment_digest": assignment["digest"],
        "facts": facts,
        "fact_held": {name: set(state) for name, state in fact_states.items()},
        "map_digest": map_digest,
        "promotion_digest": promotion_digest,
        "maps_digest": maps_digest,
        "ids": ids,
        "tables": tables,
    }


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


def work(source: str, item: dict[str, Any], lookups: dict[str, str], memory: str, tmp_root: str, prefix: str) -> dict:
    """One block: build stage, the projections with their checks, upload. Runs in a worker process."""
    import duckdb

    from ingestion.common import r2
    from warehouse import entity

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
                    unique_key=table["unique_key"],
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
            facts = split_rows(work_dir, memory)  # grain both ways, then one sorted file per table
            phases["split"] = time.monotonic() - step_started
        except entity.EntityModelError as exc:  # verdict on the block under this recipe
            phases["sql"] = time.monotonic() - started - phases["read"]
            out.update(status="rejected", error=str(exc)[:1000])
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


def commit_phases(tables: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per table: commits, attempts, data files added and deleted, manifests after the last commit, and seconds by
    phase (et.PHASES) in total and per commit."""
    out = {}
    for name, item in sorted(tables.items()):
        n = item["commits"]
        out[name] = {
            **{k: item[k] for k in ("commits", "attempts", "data_files_added", "data_files_deleted", "manifests")},
            "seconds": {phase: round(item["seconds"][phase], 1) for phase in et.PHASES},
            "mean_seconds": {phase: round(item["seconds"][phase] / n, 2) for phase in et.PHASES} if n else {},
        }
    return out


COMMIT_PHASES_NOTICE = 3600  # characters of one commit phases notice (report.ANNOTATION_LIMIT is 3900)


def annotate_commit_phases(source: str, phases: dict[str, dict[str, Any]]) -> None:
    """The per-table commit phases as notices, as many as the annotation limit needs: per table [commits,
    attempts, data files added, deleted, manifests, [total seconds by phase], [mean seconds by phase]]."""
    rows = {
        name: [
            t["commits"],
            t["attempts"],
            t["data_files_added"],
            t["data_files_deleted"],
            t["manifests"],
            [round(t["seconds"][p]) for p in et.PHASES],
            [t["mean_seconds"].get(p, 0) for p in et.PHASES],
        ]
        for name, t in phases.items()
    }
    head = {"columns": ["commits", "attempts", "files_added", "files_deleted", "manifests", "seconds", "mean_seconds"]}
    head["phases"] = list(et.PHASES)
    parts: list[dict[str, Any]] = []
    for name, row in rows.items():
        if not parts or len(json.dumps({**head, "tables": {**parts[-1], name: row}})) > COMMIT_PHASES_NOTICE:
            parts.append({})
        parts[-1][name] = row
    for number, part in enumerate(parts, 1):
        annotate("notice", f"{source} gold commit phases {number}/{len(parts)}", {**head, "tables": part})


def main(argv=None) -> int:
    """Command line: 0 when every block is built, 2 when blocks are left or a removal was refused."""
    return 0 if run(argv)["result"] in ("complete", "not_started") else 2


def activity(source: str, minutes: float, block_filter: str = "") -> int:
    """The Pipeline activity ``gold.observations``. ``block_filter``: block ids or globs, comma separated;
    `*` is every block; empty continues a load that was started and never starts the first one. A run that
    reaches its time budget is not a failure: its blocks are committed and the next run continues (0, with a
    warning annotation). Failed blocks or a refused removal fail the run (2)."""
    argv = ["--source", source, "--minutes", f"{max(minutes, 5):.0f}"]
    patterns = [part.strip() for part in block_filter.replace(" ", ",").split(",") if part.strip()]
    if not patterns:
        argv.append("--continue-only")
    elif "*" not in patterns:
        argv += ["--only", *patterns]
    return 0 if run(argv)["result"] in ("complete", "not_started", "incomplete_time_budget") else 2


def completeness(source: str) -> dict[str, Any]:
    """Gold against Silver for the source, from file lists (and the geography rows when the map changed):
    blocks holding the expected recipe. Reads only."""
    from pyiceberg.exceptions import NoSuchTableError

    cat = bf.retry(catalog, "catalog")
    with tempfile.TemporaryDirectory() as directory:
        _, geo_map = export_lookups(cat, source, Path(directory))
        _, promotion = export_promotion(cat, source, Path(directory))
        paths, digest = export_assignment(source, Path(directory))
        try:
            p = plan(
                cat,
                source,
                model_digest(source),
                geo_map,
                "gold",
                REJECTED,
                None,
                create=False,
                promotion=promotion,
                assignment={"paths": paths, "digest": digest},
            )
        except NoSuchTableError as exc:
            return {"source": source, "error": f"table missing: {exc}"}
    return {
        "source": source,
        "blocks_in_silver": p["blocks"],
        "gold_complete": len(p["complete"]),
        "to_build": len(p["todo"]),
        "remapped_geography": p["remapped"],
        "remapped_promotion": p["remapped_promotion"],
        "remapped_assignment": p["remapped_assignment"],
        "rejected": len(p["rejected"]),
        "rejected_sample": p["rejected"][:10],
        "excluded": len(p["excluded"]),
        "excluded_sample": sorted(p["excluded"])[:10],
        "to_remove": len(p["gone"]),
    }


if __name__ == "__main__":
    raise SystemExit(main())
