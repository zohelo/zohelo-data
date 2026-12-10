"""Dev trial of P4 PR 4 (#3672, Deliverable #3665): the per-block writer to subject facts.

Scratch only: namespaces and prefixes zz_dev_p4wa (main's writer), zz_dev_p4wb (this branch), zz_dev_p4wc (concurrent
commits), all removed at the start and at the end. Reads production Silver, the Gold lookups and production catalogue
metadata (sizes) and gold.dim_geography / dim_unit / dim_source / dim_measure (read-only).

1. Sample: ~50 blocks per big source (eurostat, gus_bdl, gus_dbw; Eurostat with the TIPS* datasets of the alignment)
   and five declared sources (every block).
2. Run A: main's writer (dev/p4w_old_observations.py, main's gold_observations.sql and gold_measures.sql) into
   zz_dev_p4wa. Run B: this branch into zz_dev_p4wb. Per-block results kept (seconds, rows, facts).
3. Keys: per block, the series_key|date_key fingerprint (ops/gold_keys.py: rows, keys, xor, sum) of A's observations
   against B's observations + subject-fact files of the block (gold_block rule:<source>:<block>): zero differences;
   a value fingerprint over the shared columns; B's checks (routing by subject area, gold_block, keys against the
   production dimensions, breakdown orphans, _measures columns, fact grain read through DuckDB's Iceberg attach).
4. Legacy tolerance: B on zz_dev_p4wa for 3 blocks per big source (tables of main's shape are evolved; the old files
   read the new columns as null; the rewritten blocks' rows left observations for the facts). Idempotence (B again:
   nothing to build). An assignment change rebuilds exactly the block holding it, which leaves its old fact.
5. Sort layouts: bytes per row of the fact rows of sample blocks, sorted by choice 4 and by series_key, date_key.
6. Catalogue operations per commit (REST requests to the catalogue, by kind) and two sources committing into one
   scratch fact at once (pyiceberg commit retries and entity_tables commit retries counted).
7. Projections: block time B/A, full-budget Eurostat runs, storage growth (gates: > 6 runs or > 8 GB architect,
   > 3 GB owner).

At most 10 notice annotations; every detail is printed to the job log between `=== BEGIN <name>` and `=== END`.
Deleted before merge. python -m dev.p4w_trial
"""

from __future__ import annotations

import contextlib
import csv
import json
import logging
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback

import duckdb

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ops import gold_keys as gk
from warehouse import observations as obs

NA, NB, NC = "zz_dev_p4wa", "zz_dev_p4wb", "zz_dev_p4wc"
BIG = ("eurostat", "gus_bdl", "gus_dbw")
DECLARED = ("who", "undp_hdr", "ilostat", "unesco_uis", "world_bank_edstats", "nbp", "cez_ari", "gddkia_gpr")
N_SAMPLE = 50
STARTED = time.monotonic()
TMP = Path("/tmp")
NOTES = 0
OLD_SQL = ("gold_observations", "gold_measures")
COMMON = (
    "series_key",
    "measure_key",
    "geography_key",
    "date_key",
    "frequency",
    "value",
    "observation_status_key",
    "source_system",
    "block_id",
    "period_label",
    "source_version",
    "raw_sha256",
)
SK = "cast(cast(cast('0x' || substr(md5({}), 1, 16) as ubigint) as bit) as bigint)"


def note(title: str, data, level: str = "notice") -> None:
    global NOTES
    log(title, data)
    if level == "notice":
        NOTES += 1
        if NOTES > 10:
            return
    text = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    print(f"::{level} title={title}::" + text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A"), flush=True)


def log(title: str, data) -> None:
    body = json.dumps(data, default=str, indent=1, ensure_ascii=False)
    print(f"=== BEGIN {title}\n{body}\n=== END {title}", flush=True)


def minutes() -> float:
    return round((time.monotonic() - STARTED) / 60, 1)


class Retrying:
    """DuckDB queries tried again on a transient R2 read error."""

    def __init__(self, con):
        self.con = con

    def execute(self, *args):
        for attempt in range(5):
            try:
                return self.con.execute(*args)
            except (duckdb.IOException, duckdb.HTTPException):
                if attempt == 4:
                    raise
                time.sleep(20 * (attempt + 1))
        return None

    def __getattr__(self, name):
        return getattr(self.con, name)


def connect(memory: str = "4GB", attach: bool = False):
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory}'; SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{TMP / 'duck'}'")
    con.execute("INSTALL httpfs; LOAD httpfs")
    for setting in ("http_retries = 8", "http_retry_wait_ms = 2000", "http_retry_backoff = 2"):
        with contextlib.suppress(duckdb.Error):
            con.execute(f"SET {setting}")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    if attach:
        con.execute("INSTALL iceberg; LOAD iceberg")
        con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
        con.execute(
            "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?, READ_ONLY)",
            [req("STORAGE_LAKEHOUSE_CATALOG_NAME"), req("STORAGE_LAKEHOUSE_CATALOG_URL")],
        )
    return Retrying(con)


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def cleanup(cat, client, ns: str) -> dict:
    """Drop every table of the scratch namespace, the namespace and its objects. The catalogue limits write requests
    (TooManyRequestsError on drop_table, Dev run 48485744057): one drop at a time, paced, retried until none is left."""
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    gone = {"tables": 0, "objects": 0, "errors": {}}
    for attempt in range(15):
        listed = cat.list_tables(ns) if (ns,) in cat.list_namespaces() else []
        if not listed:
            break
        for table_id in listed:
            try:
                cat.drop_table(table_id)
                gone["tables"] += 1
            except Exception as exc:
                key = type(exc).__name__
                gone["errors"][key] = gone["errors"].get(key, 0) + 1
            time.sleep(0.5)
        time.sleep(min(10 * (attempt + 1), 60))
    for _ in range(6):
        with contextlib.suppress(Exception):
            if (ns,) in cat.list_namespaces():
                cat.drop_namespace(ns)
        if (ns,) not in cat.list_namespaces():
            break
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    gone["objects_left"] = sum(
        len(p.get("Contents", []))
        for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/")
    )
    gone["namespace_left"] = (ns,) in cat.list_namespaces()
    gone["tables_left"] = len(cat.list_tables(ns)) if gone["namespace_left"] else 0
    return gone


# ---- catalogue requests and commit retries ----

COUNTS: dict[str, int] = {}
LOCK = threading.Lock()
RETRIES = {"pyiceberg": 0}


def instrument() -> list[dict]:
    """Count REST requests to the catalogue by kind, per entity_tables.replace call (one table of one commit)."""
    import requests

    base = req("STORAGE_LAKEHOUSE_CATALOG_URL").rstrip("/")
    original = requests.Session.request

    local = threading.local()

    def request(self, method, url, *args, **kwargs):
        if str(url).startswith(base):
            kind = "commit" if method.upper() == "POST" and "/tables/" in str(url) else f"{method.upper()}"
            with LOCK:
                COUNTS[kind] = COUNTS.get(kind, 0) + 1
            mine = getattr(local, "counts", None)
            if mine is not None:
                mine[kind] = mine.get(kind, 0) + 1
        return original(self, method, url, *args, **kwargs)

    requests.Session.request = request
    calls: list[dict] = []
    replace = et.replace

    def counted(cat, table_id, entity_column, wanted, stats_columns, operation, chunk_size=et.CHUNK):
        local.counts = {}  # the requests of this thread's call (commits run side by side, COMMIT_THREADS)
        started = time.monotonic()
        try:
            out = replace(cat, table_id, entity_column, wanted, stats_columns, operation, chunk_size)
        finally:
            mine, local.counts = local.counts, None
        with LOCK:
            calls.append(
                {
                    "table": table_id[1],
                    "entities": len(wanted),
                    "seconds": round(time.monotonic() - started, 2),
                    "requests": mine,
                }
            )
        return out

    et.replace = counted

    class Handler(logging.Handler):
        def emit(self, record):
            if "concurrent update" in record.getMessage():
                RETRIES["pyiceberg"] += 1

    logging.getLogger("pyiceberg").addHandler(Handler())
    return calls


# ---- sample ----


def sample(cat) -> dict:
    rng = random.Random(3672)
    out = {}
    for source in BIG:
        silver = obs.silver_blocks(cat, source)
        low, high = {"eurostat": (300_000, 40_000_000), "gus_bdl": (30_000, 30_000_000)}.get(
            source, (20_000, 30_000_000)
        )
        pool = sorted(b for b, v in silver.items() if low <= v["bytes"] <= high)
        first = []
        if source == "eurostat":
            tips = [b for b in silver if b.startswith("TIPS") and silver[b]["bytes"] <= high]
            first = sorted(rng.sample(tips, min(6, len(tips))))
        rest = [b for b in pool if b not in first]
        chosen = sorted(set(first + rng.sample(rest, max(0, min(len(rest), N_SAMPLE - len(first))))))
        out[source] = {"sample": chosen, "silver": silver, "blocks_in_silver": len(silver)}
    skipped = {}
    for source in DECLARED:
        if len([s for s in out if s not in BIG]) == 5:
            break
        try:
            silver = obs.silver_blocks(cat, source)
            rows = sum(v["rows"] for v in silver.values())
            if rows > 12_000_000:
                skipped[source] = f"{rows} Silver rows"
                continue
            out[source] = {"sample": sorted(silver), "silver": silver, "blocks_in_silver": len(silver)}
        except Exception as exc:
            skipped[source] = f"{type(exc).__name__}: {str(exc)[:200]}"
    log("declared sources skipped", skipped)
    return out


# ---- runs ----

BRIEF = (
    "result",
    "todo",
    "built",
    "rows",
    "rows_in_facts",
    "series",
    "bytes",
    "rejected",
    "rejected_blocks",
    "failed",
    "failed_blocks",
    "remapped_geography",
    "remapped_promotion",
    "remapped_assignment",
    "rows_by_fact",
    "minutes",
    "commit_seconds",
    "worker_seconds",
)


def brief(out: dict) -> dict:
    return {k: out.get(k) for k in BRIEF if k in out}


def old_entity_dir() -> Path:
    target = TMP / "old_entity"
    if not target.exists():
        shutil.copytree("warehouse/entity", target)
        for model in OLD_SQL:
            shutil.copyfile(f"dev/p4w_old/{model}.sql", target / f"{model}.sql")
    return target


def run_old(source: str, blocks: list[str], ns: str) -> tuple[dict, list[dict]]:
    dump = TMP / f"a_{source}.json"
    dump.unlink(missing_ok=True)
    env = {**os.environ, "P4W_DUMP": str(dump), "P4W_OLD_ENTITY": str(old_entity_dir())}
    cmd = [sys.executable, "-m", "dev.p4w_old_observations", "--source", source, "--trial", ns, "--minutes", "100"]
    proc = subprocess.run([*cmd, "--only", *blocks], env=env, capture_output=True, text=True)
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{") and '"operation"' in ln]
    if not lines:
        raise RuntimeError(f"run A {source} printed no result (exit {proc.returncode}): {proc.stderr[-2000:]}")
    return json.loads(lines[-1]), (json.loads(dump.read_text()) if dump.exists() else [])


def run_new(source: str, blocks: list[str], ns: str) -> tuple[dict, list[dict]]:
    captured: list[dict] = []
    original = obs.coverage

    def coverage(source_, p, built, removed):
        captured.extend(built)
        return original(source_, p, built, removed)

    obs.coverage = coverage
    try:
        out = obs.run(["--source", source, "--trial", ns, "--minutes", "100", "--only", *blocks])
    finally:
        obs.coverage = original
    return out, captured


def states(cat, source: str, ns: str) -> dict:
    out = {}
    for name in obs.TABLES:
        try:
            out[name] = et.state(cat.load_table((ns, f"{source}_{name}")), "block_id")
        except Exception:
            out[name] = {}
    facts = obs.fact_tables(cat, ns)
    out["facts"] = {name: obs.fact_state(table, source) for name, table in facts.items()}
    return out


def paths_of(state: dict, blocks) -> list[str]:
    return [p for b in blocks for p in state.get(b, {}).get("paths", [])]


def rows_paths(st: dict, blocks) -> list[str]:
    """B: the block's observations file and its subject-fact files."""
    return paths_of(st["observations"], blocks) + [p for f in st["facts"].values() for p in paths_of(f, blocks)]


# ---- checks ----


def keys_compare(con, source: str, blocks: list[str], a: dict, b: dict) -> dict:
    pa_, pb = paths_of(a["observations"], blocks), rows_paths(b, blocks)
    if not pa_ or not pb:
        return {"missing": [len(pa_), len(pb)]}
    measured = {}
    for side, paths in (("A", pa_), ("B", pb)):
        measured[side] = {
            "block_column": "block_id",
            "blocks_selected": sorted(blocks),
            "tables": {f"{source}_rows": gk.measure(con, files(paths), gk.FACT_KEY, None, "block_id", True)},
        }
    diff = gk.compare(measured["A"], measured["B"])
    cols = ", ".join(COMMON)
    fp = {}
    for side, paths in (("A", pa_), ("B", pb)):
        fp[side] = dict(
            con.execute(
                "select block_id, sum(hash(t)::hugeint)::varchar from "
                f"(select {cols} from {files(paths)}) as t group by 1"
            ).fetchall()
        )
    value_diff = sorted(k for k in fp["A"].keys() | fp["B"].keys() if fp["A"].get(k) != fp["B"].get(k))
    sa, sb = paths_of(a["series"], blocks), paths_of(b["series"], blocks)
    series_cols = "series_key, measure_key, geography_key, frequency, unit_key, sex_key, is_total, breakdown_sk, points"
    series_fp = [
        dict(
            con.execute(
                f"select block_id, sum(hash(t)::hugeint)::varchar from (select block_id, {series_cols} from "
                f"{files(p)}) as t group by 1"
            ).fetchall()
        )
        for p in (sa, sb)
    ]
    total = measured["B"]["tables"][f"{source}_rows"]["total"] or {}
    return {
        "blocks": len(blocks),
        "rows": total.get("rows"),
        "keys": total.get("keys"),
        "gold_keys_differences": len(diff),
        "first_differences": diff[:5],
        "value_fingerprint_blocks_differing": len(value_diff),
        "value_differing_examples": value_diff[:5],
        "series_blocks_differing": len([k for k in series_fp[0] if series_fp[0].get(k) != series_fp[1].get(k)]),
    }


def b_checks(con, source: str, blocks: list[str], b: dict) -> dict:
    rows = rows_paths(b, blocks)
    meas, bd = paths_of(b["measures"], blocks), paths_of(b["breakdown"], blocks)
    obs_paths = paths_of(b["observations"], blocks)
    if not rows or not meas:
        return {"missing": True}
    con.execute(f"create or replace temp table m as select * from {files(meas)}")
    one = lambda q, params=None: con.execute(q, params).fetchone() if params else con.execute(q).fetchone()  # noqa: E731
    out = {
        "measures (rows, null new columns)": one(
            "select count(*), count(*) filter (where indicator_sk is null or source_sk is null or unit_sk is null or "
            "additivity is null or additivity_basis is null or domain_key is null or subject_area is null) from m"
        ),
        "measures by subject_area": con.execute(
            "select subject_area, count(*) from m group by 1 order by 2 desc"
        ).fetchall(),
        "measures by additivity (additivity, basis, n)": con.execute(
            "select additivity, additivity_basis, count(*) from m group by all order by 3 desc"
        ).fetchall(),
        "unassigned measures (examples)": [
            r[0]
            for r in con.execute("select measure_key from m where subject_area = '_U' order by 1 limit 5").fetchall()
        ],
        "indicator_sk formula mismatches": one(
            "select count(*) from m where indicator_sk <> " + SK.format("'indicator|' || measure_key")
        )[0],
    }
    facts = {name: paths_of(f, blocks) for name, f in b["facts"].items() if paths_of(f, blocks)}
    misrouted = 0
    by_fact = {}
    words = obs.fact_frequencies()
    for name, paths in facts.items():
        n, bad, wrong_block, _ = one(
            f"""with f as (select *, row_number() over () as rn from {files(paths)})
            select count(*),
                count(*) filter (where 'fact_' || m.subject_area || '_' || coalesce(w.word, '?') <> '{name}'),
                count(*) filter (where f.gold_block <> 'rule:' || f.source_system || ':' || f.block_id),
                0
            from f left join m using (measure_key)
            left join (select unnest(?) as frequency, unnest(?) as word) as w on f.frequency = w.frequency""",
            [list(words), list(words.values())],
        )
        by_fact[name] = n
        misrouted += bad + wrong_block
    out["rows by fact"] = by_fact
    out["fact rows misrouted or wrong gold_block"] = misrouted
    if obs_paths:
        out["observations rows (all, whose measure has a subject and a fact word)"] = one(
            f"""select count(*), count(*) filter (where m.subject_area <> '_U' and o.frequency in
            (select unnest(?))) from {files(obs_paths)} as o left join m using (measure_key)""",
            [list(words)],
        )
    if bd:
        out["breakdown_sk orphans in rows"] = one(
            f"select count(*) from (select distinct block_id, breakdown_sk from {files(rows)}) as r "
            f"anti join (select block_id, breakdown_sk from {files(bd)}) using (block_id, breakdown_sk)"
        )[0]
    # keys against the production dimensions (dbt's poc_sk), where the natural key is a member there
    out["geography_sk vs gold.dim_geography (rows checked, mismatches)"] = one(
        f"""select count(*), count(*) filter (where g.geography_sk <> r.geography_sk)
        from (select distinct geography_key, geography_sk from {files(rows)} where geography_key <> '_X') as r
        inner join r2.gold.dim_geography as g using (geography_key)"""
    )
    out["unit_sk vs gold.dim_unit (checked, mismatches)"] = one(
        f"""select count(*), count(*) filter (where u.unit_sk <> r.unit_sk)
        from (select distinct unit_key, unit_sk from {files(rows)}) as r
        inner join r2.gold.dim_unit as u using (unit_key)"""
    )
    out["source_sk vs gold.dim_source (checked, mismatches)"] = one(
        f"""select count(*), count(*) filter (where s.source_sk <> r.source_sk)
        from (select distinct source_system, source_sk from {files(rows)}) as r
        inner join r2.gold.dim_source as s using (source_system)"""
    )
    out["_X geography_sk distinct per source code (rows, codes, keys)"] = one(
        f"""select count(*), count(distinct series_key), count(distinct geography_sk)
        from {files(rows)} where geography_key = '_X'"""
    )
    return out


def fact_grain(con, ns: str) -> dict:
    out = {}
    names = [t[1] for t in catalog().list_tables(ns) if t[1].startswith("fact_")]
    for name in sorted(names):
        try:
            out[name] = con.execute(
                f"select count(*), count(*) - count(distinct (series_key, date_key)), count(distinct gold_block) "
                f"from r2.{ns}.{name}"
            ).fetchone()
        except Exception as exc:
            out[name] = f"{type(exc).__name__}: {str(exc)[:200]}"
    return out


def legacy_check(cat, con, source: str, rewritten: list[str], legacy: list[str], a_keys: dict) -> dict:
    """zz_dev_p4wa after B rewrote some blocks: schema evolved, old files read null, rewritten rows moved."""
    from pyiceberg.expressions import In

    out = {}
    for name in ("observations", "measures"):
        table = cat.load_table((NA, f"{source}_{name}"))
        new_cols = [c for c, _ in obs.TABLES[name]["columns"]][12 if name == "observations" else 19 :]
        data = table.scan(
            row_filter=In("block_id", [*rewritten, *legacy]), selected_fields=("block_id", *new_cols)
        ).to_arrow()
        rows = data.to_pylist()
        out[name] = {
            "schema_columns": len(table.schema().fields),
            "legacy rows (all new columns null)": [
                sum(1 for r in rows if r["block_id"] in legacy),
                sum(1 for r in rows if r["block_id"] in legacy and all(r[c] is None for c in new_cols)),
            ],
            "rewritten rows (new columns set)": [
                sum(1 for r in rows if r["block_id"] in rewritten),
                sum(1 for r in rows if r["block_id"] in rewritten and all(r[c] is not None for c in new_cols)),
            ],
        }
    out["duckdb attach read observations (rows)"] = con.execute(
        f"select count(*) from r2.{NA}.{source}_observations"
    ).fetchone()[0]
    st = states(cat, source, NA)
    pb = rows_paths(st, rewritten)
    measured = {
        "block_column": "block_id",
        "blocks_selected": sorted(rewritten),
        "tables": {f"{source}_rows": gk.measure(con, files(pb), gk.FACT_KEY, None, "block_id", True)},
    }
    out["keys of rewritten blocks vs run A (differences)"] = gk.compare(a_keys, measured)[:5]
    return out


def a_measured(con, source: str, blocks: list[str], a: dict) -> dict:
    return {
        "block_column": "block_id",
        "blocks_selected": sorted(blocks),
        "tables": {
            f"{source}_rows": gk.measure(
                con, files(paths_of(a["observations"], blocks)), gk.FACT_KEY, None, "block_id", True
            )
        },
    }


def assignment_change(cat, con, block: str) -> dict:
    """Give one Eurostat block's measures another domain (a longer pattern row): the plan rebuilds exactly that block,
    and the rebuild moves its rows to the new subject's fact, leaving no file in the old one."""
    before = states(cat, "eurostat", NB)
    held_in = sorted(n for n, f in before["facts"].items() if block in f)
    meas = paths_of(before["measures"], [block])
    current = con.execute(f"select distinct subject_area from {files(meas)}").fetchall()
    with open("warehouse/seeds/domain.csv", encoding="utf-8") as handle:
        domains = list(csv.DictReader(handle))
    statistical = set(obs.statistical_subjects())
    target = next(
        d for d in domains if d["subject_area"] in statistical and d["subject_area"] not in {c[0] for c in current}
    )
    original = obs.export_assignment

    def patched(source, directory):
        paths, digest = original(source, directory)
        if source == "eurostat":
            import pyarrow as pa
            import pyarrow.parquet as pq

            data = pq.read_table(paths["subject_rows"]).to_pylist()
            data.append({"measure_key_pattern": f"eurostat:{block}:%", "domain_key": target["domain_key"]})
            pq.write_table(pa.Table.from_pylist(data), paths["subject_rows"])
            digest += "x"
        return paths, digest

    obs.export_assignment = patched
    try:
        with tempfile.TemporaryDirectory() as directory:
            paths, digest = obs.export_assignment("eurostat", Path(directory))
            _, geo_map = obs.export_lookups(cat, "eurostat", Path(directory))
            _, promotion = obs.export_promotion(cat, "eurostat", Path(directory))
            sampled = sorted(before["measures"])
            p = obs.plan(
                cat,
                "eurostat",
                obs.model_digest("eurostat"),
                geo_map,
                NB,
                (NB, obs.REJECTED[1]),
                {b.upper() for b in sampled},
                create=False,
                promotion=promotion,
                assignment={"paths": paths, "digest": digest},
            )
        out = {
            "block": block,
            "from": [c[0] for c in current],
            "to": target["subject_area"],
            "plan (todo, remapped_assignment, blocks in plan)": [len(p["todo"]), p["remapped_assignment"], p["blocks"]],
            "todo blocks": [c["block"] for c in p["todo"]][:5],
        }
        result, _ = run_new("eurostat", [block], NB)
        out["run"] = brief(result)
    finally:
        obs.export_assignment = original
    after = states(cat, "eurostat", NB)
    out["facts holding the block (before, after)"] = [
        held_in,
        sorted(n for n, f in after["facts"].items() if block in f),
    ]
    return out


# ---- sort layouts ----


def layouts(con, plan_: dict, b_states: dict, a_states: dict) -> dict:
    out = {}
    box = time.monotonic() + 20 * 60
    cols = ", ".join(c for c, _ in obs.FACT_COLUMNS)
    for source, item in plan_.items():
        tot = {
            "rows": 0,
            "choice4": 0,
            "series_date": 0,
            "unsorted": 0,
            "a_obs": 0,
            "blocks": 0,
            "t_choice4": 0.0,
            "t_series": 0.0,
        }
        for block in item["sample"][:25]:
            if time.monotonic() > box:
                break
            paths = rows_paths(b_states[source], [block])
            if not paths:
                continue
            work = Path(tempfile.mkdtemp(dir=TMP))
            try:
                local = work / "rows.parquet"
                con.execute(f"copy (select {cols} from {files(paths)}) to '{local}' (format parquet)")
                n = con.execute(f"select count(*) from read_parquet('{local}')").fetchone()[0]
                sizes = {}
                for name, order in (
                    ("choice4", ", ".join(obs.FACT_SORT)),
                    ("series_date", "series_key, date_key"),
                    ("unsorted", None),
                ):
                    target = work / f"{name}.parquet"
                    started = time.monotonic()
                    con.execute(
                        f"copy (select {cols} from read_parquet('{local}') {'order by ' + order if order else ''}) "
                        f"to '{target}' (format parquet, compression zstd, row_group_size {obs.ROW_GROUP})"
                    )
                    sizes[name] = (target.stat().st_size, time.monotonic() - started)
                tot["rows"] += n
                tot["blocks"] += 1
                for name in ("choice4", "series_date", "unsorted"):
                    tot[name] += sizes[name][0]
                tot["t_choice4"] += sizes["choice4"][1]
                tot["t_series"] += sizes["series_date"][1]
                tot["a_obs"] += a_states[source]["observations"].get(block, {}).get("bytes", 0)
            except Exception as exc:
                print(f"layout {source} {block}: {type(exc).__name__}: {exc}", flush=True)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        if tot["rows"]:
            out[source] = {
                "blocks": tot["blocks"],
                "rows": tot["rows"],
                "bytes_per_row (choice 4 sort, series_key+date_key sort, unsorted, today's 12-column observations)": [
                    round(tot[k] / tot["rows"], 2) for k in ("choice4", "series_date", "unsorted", "a_obs")
                ],
                "sort seconds (choice 4, series_key+date_key)": [round(tot["t_choice4"], 1), round(tot["t_series"], 1)],
            }
    return out


# ---- concurrent commits ----

CONCURRENT = """
import json, logging, sys, time
from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog
retries = {"pyiceberg": 0}
class H(logging.Handler):
    def emit(self, record):
        if "concurrent update" in record.getMessage():
            retries["pyiceberg"] += 1
logging.getLogger("pyiceberg").addHandler(H())
table_id, wanted = json.loads(sys.argv[1]), json.loads(sys.argv[2])
cat = catalog()
started = time.monotonic()
out = et.replace(cat, tuple(table_id), "gold_block", wanted, ["gold_block"], "p4w-concurrent", chunk_size=1)
print("RESULT " + json.dumps({**out, **retries, "seconds": round(time.monotonic() - started, 1)}))
"""


def concurrent(cat, client, con, b_by_source: dict) -> dict:
    """Two sources commit into one scratch fact at once, one block per commit (worst case)."""
    picks = {}
    for source, st in b_by_source.items():
        for name, f in st["facts"].items():
            for held in f.values():
                picks.setdefault(source, (name, held["paths"][0]))
                break
        if len(picks) == 2:
            break
    if len(picks) < 2:
        return {"skipped": "fewer than two sources with fact files"}
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    table_id = (NC, "fact_labour_market_annual")
    obs.ensure_fact(cat, table_id)
    wanted_by = {}
    for source, (_, path) in picks.items():
        wanted = {}
        for k in range(15):
            block = f"CONC{k:02d}"
            local = TMP / f"conc_{source}_{k}.parquet"
            con.execute(
                f"copy (select * replace ('rule:{source}:{block}' as gold_block, '{block}' as block_id) from "
                f"read_parquet('{path}')) to '{local}' (format parquet, compression zstd)"
            )
            key = f"{NC}/gold/{source}/fact/{block}/{k}.parquet"
            client.upload_file(str(local), bucket, key)
            wanted[f"rule:{source}:{block}"] = [f"s3://{bucket}/{key}"]
        wanted_by[source] = wanted
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", CONCURRENT, json.dumps(list(table_id)), json.dumps(w)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for w in wanted_by.values()
    ]
    results = []
    for proc in procs:
        stdout, stderr = proc.communicate()
        line = next((ln for ln in stdout.splitlines() if ln.startswith("RESULT ")), None)
        results.append(
            {
                "exit": proc.returncode,
                "result": json.loads(line[7:]) if line else None,
                "entity_tables commit_retry lines": stdout.count('"commit_retry"'),
                "stderr": stderr[-400:] if proc.returncode else "",
            }
        )
    held = et.state(cat.load_table(table_id), "gold_block")
    expected = {k: v for w in wanted_by.values() for k, v in w.items()}
    return {
        "sources": {s: v[0] for s, v in picks.items()},
        "commits per process": 15,
        "processes": results,
        "final partitions as intended": all(
            set(held.get(k, {}).get("paths", [])) == set(v) for k, v in expected.items()
        )
        and len(held) == len(expected),
    }


# ---- projections ----


def production_sizes(cat) -> dict:
    out = {}
    for source in sorted(obs.SOURCES):
        entry = {}
        for name in ("observations", "measures", "series"):
            try:
                summary = cat.load_table(("gold", f"{source}_{name}")).current_snapshot().summary
                entry[name] = int(summary["total-files-size"] or 0)
            except Exception:
                entry[name] = 0
        out[source] = entry
    return out


def projections(
    plan_: dict, a_built: dict, b_built: dict, a_states: dict, b_states: dict, sizes: dict, a_out: dict, b_out: dict
) -> dict:
    out: dict = {}
    phases = ("read", "sql", "write")
    out["worker seconds (read+sql+write) A, B, B/A; commit seconds A, B; run minutes A, B"] = {
        s: [
            sum((a_out[s].get("worker_seconds") or {}).get(k, 0) for k in phases),
            sum((b_out[s].get("worker_seconds") or {}).get(k, 0) for k in phases),
            round(
                sum((b_out[s].get("worker_seconds") or {}).get(k, 0) for k in phases)
                / max(sum((a_out[s].get("worker_seconds") or {}).get(k, 0) for k in phases), 1),
                3,
            ),
            a_out[s].get("commit_seconds"),
            b_out[s].get("commit_seconds"),
            a_out[s].get("minutes"),
            b_out[s].get("minutes"),
        ]
        for s in plan_
        if s in a_out and s in b_out
    }
    for source in plan_:
        a = {r["block"]: r for r in a_built.get(source, [])}
        b = {r["block"]: r for r in b_built.get(source, [])}
        both = sorted(a.keys() & b.keys())
        if not both:
            continue
        ta, tb = sum(a[x]["seconds"] for x in both), sum(b[x]["seconds"] for x in both)
        ratios = sorted(b[x]["seconds"] / max(a[x]["seconds"], 0.1) for x in both)
        a_bytes = sum(
            a_states[source][t].get(x, {}).get("bytes", 0) for x in both for t in ("observations", "measures")
        )
        b_bytes = sum(
            b_states[source][t].get(x, {}).get("bytes", 0) for x in both for t in ("observations", "measures")
        )
        b_bytes += sum(f.get(x, {}).get("bytes", 0) for f in b_states[source]["facts"].values() for x in both)
        out[source] = {
            "blocks": len(both),
            "block_seconds (A, B, B/A)": [round(ta, 1), round(tb, 1), round(tb / ta, 3) if ta else None],
            "per-block ratio (median, p90, max)": [
                round(ratios[len(ratios) // 2], 3),
                round(ratios[int(len(ratios) * 0.9)], 3),
                round(ratios[-1], 3),
            ],
            "observations+measures bytes (A) vs observations+facts+measures (B), ratio": [
                a_bytes,
                b_bytes,
                round(b_bytes / a_bytes, 4) if a_bytes else None,
            ],
        }
    # storage: the per-block sources' observations + measures in production, scaled by the sample ratio of each big
    # source (the declared sources' pooled ratio for the others)
    key = "observations+measures bytes (A) vs observations+facts+measures (B), ratio"
    pooled = [v[key] for s, v in out.items() if s in plan_ and s not in BIG and key in v]
    pooled_ratio = sum(x[1] for x in pooled) / max(sum(x[0] for x in pooled), 1) if pooled else 1.0
    growth = 0.0
    today = 0
    for source, entry in sizes.items():
        base = entry["observations"] + entry["measures"]
        today += base
        measured = out.get(source, {}).get("observations+measures bytes (A) vs observations+facts+measures (B), ratio")
        ratio = (measured[2] if measured and measured[2] else None) or (pooled_ratio if source not in BIG else 1.0)
        growth += base * (ratio - 1)
    out["storage"] = {
        "production observations+measures bytes (all per-block sources)": today,
        "steady-state growth GB (new files replace old)": round(growth / 1e9, 2),
        "transient GB until the replaced files are removed (old + new)": round((today + growth) / 1e9, 2),
        "gate_above_3gb_owner": growth > 3e9,
        "gate_above_8gb_architect": growth > 8e9,
    }
    # full-budget Eurostat runs: seconds = a + b * Silver bytes, fitted on run B's sample (and run A's for today)
    silver = plan_["eurostat"]["silver"]

    def runs(built: dict) -> tuple[float, list]:
        pts = [(silver[r["block"]]["bytes"], r["seconds"]) for r in built.get("eurostat", []) if r["block"] in silver]
        if len(pts) < 3:
            return float("nan"), []
        mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
        slope = sum((x - mx) * (y - my) for x, y in pts) / max(sum((x - mx) ** 2 for x, _ in pts), 1)
        intercept = my - slope * mx
        alone = {k for k, v in silver.items() if v["rows"] > obs.BIG_ROWS}
        parallel = sum(max(intercept + slope * v["bytes"], 1.0) for k, v in silver.items() if k not in alone)
        serial = sum(
            max(intercept + slope * v["bytes"], v["bytes"] / obs.SERIAL_BYTES_PER_MINUTE * 60)
            for k, v in silver.items()
            if k in alone
        )
        return (parallel / 3 + serial) / (285 * 60), [round(intercept, 2), slope, len(pts)]

    ra, fa = runs(a_built)
    rb, fb = runs(b_built)
    out["eurostat_full_budget_runs"] = {
        "blocks_in_silver": len(silver),
        "runs today (A fit), new (B fit)": [round(ra, 2), round(rb, 2)],
        "fit A, fit B (intercept, seconds per byte, points)": [fa, fb],
        "gate_more_than_six_runs": rb > 6,
    }
    return out


def dim_measure_hand_keys(con) -> list:
    """The SQL of tests/dim_measure_hand_key_feed.sql on production gold.dim_measure (D29: must be empty)."""
    return con.execute(
        "select measure_key from r2.gold.dim_measure where regexp_matches(measure_key, '@[A-Z]$') limit 5"
    ).fetchall()


def main() -> int:
    global TMP
    tmp = Path("/mnt/p4wtrial")
    try:
        subprocess.run(["sudo", "mkdir", "-p", str(tmp)], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), str(tmp)], check=True)
    except Exception:
        tmp = Path(tempfile.mkdtemp(prefix="p4wtrial"))
    TMP = tmp
    (TMP / "duck").mkdir(parents=True, exist_ok=True)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = str(TMP / "duck")
    cat, client = catalog(), s3()
    obs.annotate = lambda *a, **k: None
    calls = instrument()
    result: dict = {}
    try:
        before = {ns: cleanup(cat, client, ns) for ns in (NA, NB, NC)}
        plan_ = sample(cat)
        note(
            "p4w 1 sample",
            {
                "cleanup_before": before,
                "digest (main, branch) eurostat": [None, obs.model_digest("eurostat")],
                **{
                    s: {
                        "blocks": len(v["sample"]),
                        "silver_rows": sum(v["silver"][b]["rows"] for b in v["sample"]),
                        "silver_bytes": sum(v["silver"][b]["bytes"] for b in v["sample"]),
                        "blocks_in_silver": v["blocks_in_silver"],
                        "tips": [b for b in v["sample"] if b.startswith("TIPS")],
                    }
                    for s, v in plan_.items()
                },
            },
        )
        a_out, a_built, b_out, b_built = {}, {}, {}, {}
        calls_before_b = len(calls)  # run A is a subprocess: only run B's replace calls are counted here
        for source, item in plan_.items():  # A then B per source, so both see the same conditions
            try:
                a_out[source], a_built[source] = run_old(source, item["sample"], NA)
            except Exception as exc:
                a_out[source] = {"error": f"{type(exc).__name__}: {str(exc)[:600]}"}
            log(
                f"run A {source} ({minutes()} min)",
                brief(a_out[source]) if "error" not in a_out[source] else a_out[source],
            )
            commits_before = len(calls)
            try:
                b_out[source], b_built[source] = run_new(source, item["sample"], NB)
            except Exception as exc:
                b_out[source] = {
                    "error": f"{type(exc).__name__}: {str(exc)[:600]}",
                    "trace": traceback.format_exc()[-1500:],
                }
            b_out[source]["replace_calls"] = len(calls) - commits_before
            log(
                f"run B {source} ({minutes()} min)",
                brief(b_out[source]) if "error" not in b_out[source] else b_out[source],
            )
        note(
            "p4w 2 runs",
            {
                s: {
                    "A": {
                        k: a_out[s].get(k)
                        for k in (
                            "result",
                            "built",
                            "rejected",
                            "failed",
                            "rows",
                            "minutes",
                            "commit_seconds",
                            "worker_seconds",
                        )
                    },
                    "B": {
                        k: b_out[s].get(k)
                        for k in (
                            "result",
                            "built",
                            "rejected",
                            "failed",
                            "rows",
                            "rows_in_facts",
                            "minutes",
                            "commit_seconds",
                            "worker_seconds",
                            "rejected_blocks",
                            "failed_blocks",
                        )
                    },
                }
                for s in plan_
            },
        )
        con = connect(attach=True)
        a_states = {s: states(cat, s, NA) for s in plan_}
        b_states = {s: states(cat, s, NB) for s in plan_}
        keys, checks = {}, {}
        for source, item in plan_.items():
            blocks = [
                b for b in item["sample"] if b in a_states[source]["observations"] and b in b_states[source]["measures"]
            ]
            try:
                keys[source] = keys_compare(con, source, blocks, a_states[source], b_states[source])
            except Exception as exc:
                keys[source] = {"error": f"{type(exc).__name__}: {str(exc)[:400]}"}
            try:
                checks[source] = b_checks(con, source, blocks, b_states[source])
            except Exception as exc:
                checks[source] = {
                    "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                    "trace": traceback.format_exc()[-800:],
                }
            log(f"checks {source}", {"keys": keys[source], "checks": checks[source]})
        grain = fact_grain(con, NB)
        try:
            hand = dim_measure_hand_keys(con)
        except Exception as exc:
            hand = f"{type(exc).__name__}: {str(exc)[:200]}"
        note(
            "p4w 3 keys",
            {
                "gold_keys (blocks, differences, value-fingerprint blocks differing, series blocks differing)": {
                    s: [
                        v.get("blocks"),
                        v.get("gold_keys_differences"),
                        v.get("value_fingerprint_blocks_differing"),
                        v.get("series_blocks_differing"),
                    ]
                    if "error" not in v
                    else v["error"]
                    for s, v in keys.items()
                },
                "fact grain in zz_dev_p4wb (rows, duplicate series_key x date_key, gold_blocks)": grain,
                "production dim_measure hand keys ending @F (D29 test SQL)": hand,
            },
        )
        note(
            "p4w 4 routing and keys",
            {
                s: {k: v for k, v in c.items() if k not in ("measures by additivity (additivity, basis, n)",)}
                for s, c in checks.items()
            },
        )
        # legacy tolerance, idempotence, assignment change (skipped when the job's time runs short: cleanup must run)
        legacy = {}
        if minutes() > 240:
            raise TimeoutError(f"{minutes()} min after the runs: optional steps skipped")
        for source in BIG:
            item = plan_[source]
            blocks = [b for b in item["sample"] if b in a_states[source]["observations"]]
            rewritten, kept = blocks[:3], blocks[3:5]
            try:
                a_keys = a_measured(con, source, rewritten, a_states[source])
                out, _ = run_new(source, rewritten, NA)
                legacy[source] = {"run": brief(out), **legacy_check(cat, con, source, rewritten, kept, a_keys)}
            except Exception as exc:
                legacy[source] = {
                    "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                    "trace": traceback.format_exc()[-800:],
                }
        try:
            again, _ = run_new("gus_dbw", plan_["gus_dbw"]["sample"], NB)
            legacy["idempotent rerun gus_dbw (todo, built)"] = [again.get("todo"), again.get("built")]
        except Exception as exc:
            legacy["idempotent rerun"] = f"{type(exc).__name__}: {exc}"
        try:
            eurostat_assigned = [
                b for b in plan_["eurostat"]["sample"] if any(b in f for f in b_states["eurostat"]["facts"].values())
            ]
            legacy["assignment change"] = assignment_change(cat, con, eurostat_assigned[0])
        except Exception as exc:
            legacy["assignment change"] = {
                "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                "trace": traceback.format_exc()[-800:],
            }
        note("p4w 5 legacy, idempotence, assignment change", legacy)
        # commits
        b_calls = calls[calls_before_b:]
        per_table: dict[str, list] = {}
        for c in b_calls:
            kind = "fact" if c["table"].startswith("fact_") else c["table"].split("_")[-1]
            per_table.setdefault(kind, []).append(c)
        commit_stats = {
            kind: {
                "calls": len(v),
                "requests per call (avg)": {
                    k: round(sum(c["requests"].get(k, 0) for c in v) / len(v), 2)
                    for k in sorted({k for c in v for k in c["requests"]})
                },
                "seconds per call (avg)": round(sum(c["seconds"] for c in v) / len(v), 2),
            }
            for kind, v in sorted(per_table.items())
        }
        try:
            conc = concurrent(cat, client, con, {s: b_states[s] for s in BIG})
        except Exception as exc:
            conc = {"error": f"{type(exc).__name__}: {str(exc)[:400]}", "trace": traceback.format_exc()[-800:]}
        note(
            "p4w 6 commits",
            {
                "replace calls by table kind (B runs)": commit_stats,
                "tables per commit (B: per source, replace calls / commits)": {
                    s: b_out[s].get("replace_calls") for s in plan_
                },
                "pyiceberg commit retries during B runs": RETRIES["pyiceberg"],
                "two sources into one fact at once": conc,
            },
        )
        lay = layouts(connect(), plan_, b_states, a_states) if minutes() < 290 else {"skipped": minutes()}
        log("layouts", lay)
        sizes = production_sizes(cat)
        log("production sizes", sizes)
        try:
            proj = projections(plan_, a_built, b_built, a_states, b_states, sizes, a_out, b_out)
        except Exception as exc:
            proj = {"error": f"{type(exc).__name__}: {str(exc)[:400]}", "trace": traceback.format_exc()[-1200:]}
        note("p4w 7 layouts and projections", {"layouts": lay, **proj})
        result = {"ok": True}
    except Exception as exc:
        note("p4w error", {"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-3000:]}, "error")
        result = {"ok": False}
    finally:
        try:
            gone = {ns: cleanup(cat, client, ns) for ns in (NA, NB, NC)}
        except Exception as exc:
            gone = {"error": str(exc)[:300]}
        note("p4w cleanup", {"cleanup": gone, "minutes": minutes()})
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
