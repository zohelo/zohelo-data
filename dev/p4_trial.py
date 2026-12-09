"""Dev trial of P3 PR 4 (#3655, Deliverable #3649): the per-block cut-over to source combination dimensions.

Scratch only: writes to the namespace and prefix zz_dev_p4 and removes both; reads production Silver, the Gold lookups
and production gold.<source>_series / _observations (read-only, for the key comparison and the largest datasets).

1. Sample: ~50 blocks per big source (eurostat, gus_bdl, gus_dbw; blocks whose production Gold holds the current Silver
   version, with age, sex and agedef datasets and BDL map subgroups first), every block of five declared sources,
   plus 3 extra blocks per big source that only run A builds (legacy files in an evolved table).
2. Run A: main's code (dev/old_observations.py, main's gold_series.sql and gold_gus_bdl_build.sql swapped in) writes
   sample + extra into zz_dev_p4. Run B: this branch's code on the same namespace (the _series table evolves), sample
   only; run B2 again (nothing to build, no remap). Run A/B per-block results are kept.
3. Checks: A vs B per table (observations, measures, geography identical; series identical but sex_key), series_key
   fingerprints of B (and A) against production for the blocks on the same Silver version (ops/gold_keys.py), the
   breakdown tables (orphans, grain both ways, slots, labels), the evolved table read by DuckDB and PyIceberg, the
   promotion remap (a changed map row rebuilds exactly the blocks holding it), series by age/sex match.
4. Storage variants of _series per block (today's, unordered with breakdown_sk, ordered by breakdown_sk, measure_key,
   geography_key) on builds rebuilt from run A's files: bytes/row and projection time; block time from runs A and B.
5. The largest Eurostat and DBW datasets by combinations (production _series files, descending by series until the
   top 20 is settled or the time box ends): combinations, series per combination, time and memory of the new steps.
6. Projections for Eurostat: storage growth and full-budget runs of the rewrite.

At most 10 notice annotations; every detail is printed to the job log between `=== BEGIN <name>` and `=== END`.
Deleted before merge. python -m dev.p4_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

import duckdb

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ops import gold_keys as gk
from warehouse import observations as obs

NS = "zz_dev_p4"
BIG = ("eurostat", "gus_bdl", "gus_dbw")
DECLARED = (
    "who",
    "undp_hdr",
    "ilostat",
    "unesco_uis",
    "world_bank_edstats",
    "nbp",
    "cez_ari",
    "gddkia_gpr",
    "wto_stats",
)
N_SAMPLE, N_EXTRA = 50, 3
ENTITY_DIR = Path("warehouse/entity")
SWAPPED = {
    "gold_series": "dev/old_gold_series.sql",
    "gold_gus_bdl_build": "dev/old_gold_gus_bdl_build.sql",
    "gold_measures": "dev/old_gold_measures.sql",
}
NS2 = "zz_dev_p4b"  # second scratch: runs A2 (main again) and B' (branch again) for the determinism check
NAIO = "NAIO_10_FCP_U4"  # the largest Eurostat dataset (11.06 M series): built by production code, A and B
OLD_TABLES = ("observations", "series", "measures", "geography")
NEW_TABLES = ("breakdown", "breakdown_slot", "breakdown_member")
STARTED = time.monotonic()
DEADLINE = STARTED + 325 * 60
TMP = Path("/tmp")
NOTES = 0


def note(title: str, data, level: str = "notice") -> None:
    global NOTES
    text = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)
    print(
        f"=== BEGIN {title}\n{json.dumps(data, default=str, indent=1, ensure_ascii=False)}\n=== END {title}", flush=True
    )
    if level == "notice":
        NOTES += 1
        if NOTES > 10:
            return
    message = text[:3880].replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{message}", flush=True)


def log(title: str, data) -> None:
    print(
        f"=== BEGIN {title}\n{json.dumps(data, default=str, indent=1, ensure_ascii=False)}\n=== END {title}", flush=True
    )


def minutes() -> float:
    return round((time.monotonic() - STARTED) / 60, 1)


class Retrying:
    """A DuckDB connection whose queries are tried again on a transient R2 read error (a partial transfer stopped the
    trial 48315931439)."""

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


def connect(memory: str = "8GB"):
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory}'; SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{TMP / 'duck'}'")
    con.execute("INSTALL httpfs; LOAD httpfs")
    # R2 cuts a GET short now and then ("Transferred a partial file", trial 48315931439): DuckDB retries it first
    for setting in ("http_retries = 8", "http_retry_wait_ms = 2000", "http_retry_backoff = 2"):
        with contextlib.suppress(duckdb.Error):
            con.execute(f"SET {setting}")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return Retrying(con)


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def cleanup(cat, client, ns: str = NS) -> dict:
    NS = ns  # noqa: N806 - the scratch namespace to remove
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    gone = {"tables": 0, "objects": 0}
    for _ in range(3):
        listed = [t[1] for t in cat.list_tables(NS)] if (NS,) in cat.list_namespaces() else []
        if not listed:
            break
        for name in listed:
            with contextlib.suppress(Exception):
                cat.drop_table((NS, name))
                gone["tables"] += 1
        time.sleep(5)
    for _ in range(6):  # a namespace emptied a moment ago can refuse the drop: wait and try again
        with contextlib.suppress(Exception):
            cat.drop_namespace(NS)
        if (NS,) not in cat.list_namespaces():
            break
        for name in [t[1] for t in cat.list_tables(NS)]:
            with contextlib.suppress(Exception):
                cat.drop_table((NS, name))
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    gone["objects_left"] = sum(
        len(p.get("Contents", []))
        for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/")
    )
    gone["namespace_left"] = (NS,) in cat.list_namespaces()
    return gone


# ---- promotion maps: production gold_stage tables when they exist, else the branch's seed rows (same columns) ----


class Rows:
    def __init__(self, table):
        self.table = table

    def scan(self, selected_fields=None):
        return self

    def to_arrow(self):
        return self.table


def seed_map(name: str):
    import pyarrow as pa

    key = "sex_key" if name == "map_sex" else "age_key"
    rows = []
    for path in sorted(glob.glob(f"warehouse/seed_rows/{name}/*.csv")):
        rows += list(csv.DictReader(open(path, encoding="utf-8")))
    columns = ("source_system", "source_dimension", "source_code", key, "match_type", "evidence")
    return pa.table({c: pa.array([r.get(c) for r in rows], pa.string()) for c in columns})


def patch_maps(cat) -> dict:
    found = {}
    for name in ("map_sex", "map_age"):
        try:
            found[name] = cat.load_table(("gold_stage", name)).current_snapshot() is not None
        except Exception:
            found[name] = False
    original = obs.load_swapped

    def load(cat_, table_id):
        if table_id[0] == "gold_stage" and table_id[1] in found and not found[table_id[1]]:
            return Rows(seed_map(table_id[1]))
        return original(cat_, table_id)

    obs.load_swapped = load
    return {f"{k}_in_production": v for k, v in found.items()}


def patch_maps_branch(cat) -> dict:
    """The branch's seed rows of map_sex and map_age always (they add rows production does not hold yet)."""
    found = {}
    for name in ("map_sex", "map_age"):
        try:
            held = cat.load_table(("gold_stage", name)).scan().to_arrow().num_rows
        except Exception:
            held = None
        found[name] = {"production_rows": held, "branch_rows": seed_map(name).num_rows}
    original = obs.load_swapped

    def load(cat_, table_id):
        if table_id[0] == "gold_stage" and table_id[1] in found:
            return Rows(seed_map(table_id[1]))
        return original(cat_, table_id)

    obs.load_swapped = load
    return found


# ---- sample ----


def prod_silver(cat, source: str) -> dict[str, str]:
    """Block -> the Silver recipe of its production gold.<source>_series file ({} when production holds no such
    table: the declared sources' per-block Gold has not been started in production)."""
    if not cat.table_exists(("gold", f"{source}_series")):
        return {}
    state = et.state(cat.load_table(("gold", f"{source}_series")), "block_id")
    return {b: obs.recipe_of_file(h["paths"][0]).split(".")[0] for b, h in state.items() if len(h["paths"]) == 1}


def sample(cat) -> dict:
    rng = random.Random(3655)
    out = {}
    for source in BIG:
        silver = obs.silver_blocks(cat, source)
        prod = prod_silver(cat, source)
        same = sorted(b for b, v in silver.items() if prod.get(b) == v["silver_recipe"])
        low, high = {"eurostat": (300_000, 40_000_000), "gus_bdl": (30_000, 30_000_000)}.get(
            source, (20_000, 30_000_000)
        )
        pool = [b for b in same if low <= silver[b]["bytes"] <= high]
        first: list[str] = []
        if source == "eurostat":
            dims = cat.load_table(("silver", "eurostat_dimensions")).scan(
                selected_fields=("dataset_id", "dimension_id")
            )
            dims = dims.to_arrow().to_pylist()
            by = {}
            for r in dims:
                by.setdefault(str(r["dataset_id"]).upper(), set()).add(str(r["dimension_id"]).lower())
            agedef = [b for b in pool if "agedef" in by.get(b, set())]
            age = [b for b in pool if "age" in by.get(b, set()) and b not in agedef]
            sex = [b for b in pool if "sex" in by.get(b, set()) and b not in agedef and b not in age]
            first = (
                rng.sample(agedef, min(5, len(agedef)))
                + rng.sample(age, min(15, len(age)))
                + rng.sample(sex, min(10, len(sex)))
            )
        elif source == "gus_bdl":
            mapped = set()
            for name in ("map_sex", "map_age"):
                for r in csv.DictReader(open(f"warehouse/seed_rows/{name}/gus_bdl.csv", encoding="utf-8")):
                    mapped.add(r["source_dimension"].split(":")[0])
            first = rng.sample([b for b in pool if b in mapped], min(20, len([b for b in pool if b in mapped])))
        rest = [b for b in pool if b not in first]
        chosen = sorted(set(first + rng.sample(rest, max(0, min(len(rest), N_SAMPLE - len(first))))))
        extra_pool = [b for b in same if b not in chosen and low <= silver[b]["bytes"] <= 3_000_000]
        extra = sorted(rng.sample(extra_pool, min(N_EXTRA, len(extra_pool))))
        out[source] = {
            "sample": chosen,
            "extra": extra,
            "same_version": set(chosen),
            "silver": silver,
            "blocks_in_silver": len(silver),
            "blocks_same_version": len(same),
        }
    declared, skipped = [], {}
    for source in DECLARED:
        if len(declared) == 5:
            break
        try:
            silver = obs.silver_blocks(cat, source)
            rows = sum(v["rows"] for v in silver.values())
            if rows > 12_000_000:
                skipped[source] = f"{rows} Silver rows"
                continue
            prod = prod_silver(cat, source)
            same = {b for b, v in silver.items() if prod.get(b) == v["silver_recipe"]}
            out[source] = {
                "sample": sorted(silver),
                "extra": [],
                "same_version": same,
                "silver": silver,
                "production_table": bool(prod),
            }
            declared.append(source)
        except Exception as exc:
            skipped[source] = f"{type(exc).__name__}: {str(exc)[:200]}"
    log("declared sources skipped", skipped)
    return out


# ---- runs ----


def summary_brief(out: dict) -> dict:
    keep = (
        "result",
        "todo",
        "built",
        "rows",
        "series",
        "combinations",
        "bytes",
        "rejected",
        "rejected_blocks",
        "failed",
        "failed_blocks",
        "remapped_geography",
        "remapped_promotion",
        "minutes",
        "worker_seconds",
        "series_by_age_match",
        "series_by_sex_match",
    )
    return {k: out.get(k) for k in keep if k in out}


def run_old(source: str, blocks: list[str], ns: str = NS) -> tuple[dict, list[dict]]:
    dump = TMP / f"a_{source}.json"
    dump.unlink(missing_ok=True)
    cmd = [sys.executable, "-m", "dev.old_observations", "--source", source, "--trial", ns, "--minutes", "110"]
    proc = subprocess.run(
        [*cmd, "--only", *blocks], env={**os.environ, "P4_DUMP": str(dump)}, capture_output=True, text=True
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{") and '"operation"' in ln]
    if not lines:
        raise RuntimeError(f"run A {source} printed no result (exit {proc.returncode}): {proc.stderr[-2000:]}")
    built = json.loads(dump.read_text()) if dump.exists() else []
    return json.loads(lines[-1]), built


def run_new(source: str, blocks: list[str], ns: str = NS) -> tuple[dict, list[dict]]:
    captured: list[dict] = []
    original = obs.coverage

    def coverage(source_, p, built, removed):
        captured.extend(built)
        return original(source_, p, built, removed)

    obs.coverage = coverage
    try:
        out = obs.run(["--source", source, "--trial", ns, "--minutes", "110", "--only", *blocks])
    finally:
        obs.coverage = original
    return out, captured


def states(cat, source: str, tables, ns: str = NS) -> dict:
    out = {}
    for name in tables:
        try:
            out[name] = et.state(cat.load_table((ns, f"{source}_{name}")), "block_id")
        except Exception:
            out[name] = {}
    return out


def paths_of(state: dict, blocks) -> list[str]:
    return [p for b in blocks for p in state.get(b, {}).get("paths", [])]


# ---- checks ----


KEYS = {
    "observations": ("series_key", "date_key"),
    "measures": ("block_id", "measure_key"),
    "geography": ("block_id", "geography_source_code"),
    "series": ("series_key",),
}
NOT_COMPARED = {"breakdown_json", "breakdown_label_json", "breakdown_sk"}  # legacy (null in B) and new (null in A)


def columns_of(con, paths: list[str]) -> list[str]:
    return [r[0] for r in con.execute(f"describe select * from {files(paths)}").fetchall()]


def column_diff(con, name: str, pa_: list[str], pb: list[str], limit: int = 3) -> dict:
    """Rows of A and B joined by the table's key: per column the rows whose value differs, with examples; and the rows
    only one side holds. Run on the blocks whose fingerprints differ."""
    key = KEYS[name]
    common = [c for c in columns_of(con, pa_) if c in set(columns_of(con, pb)) and c not in NOT_COMPARED]
    compared = [c for c in common if c not in key]
    on = " and ".join(f"a.{k} is not distinct from b.{k}" for k in key)
    con.execute(f"create or replace temp table da as select {', '.join(common)} from {files(pa_)}")
    con.execute(f"create or replace temp table db as select {', '.join(common)} from {files(pb)}")
    one = lambda q: con.execute(q).fetchone()[0]  # noqa: E731
    out = {
        "rows (A, B)": [one("select count(*) from da"), one("select count(*) from db")],
        "only_in_A": one(f"select count(*) from da as a anti join db as b on {on}"),
        "only_in_B": one(f"select count(*) from db as a anti join da as b on {on}"),
        "columns": {},
    }
    counts = con.execute(
        "select "
        + ", ".join(f"count(*) filter (where a.{c} is distinct from b.{c})" for c in compared)
        + f" from da as a join db as b on {on}"
    ).fetchone()
    for c, n in zip(compared, counts, strict=True):
        if not n:
            continue
        keys = ", ".join(f"a.{k}" for k in key)
        out["columns"][c] = {
            "rows": n,
            "blocks": one(
                f"select count(distinct a.block_id) from da as a join db as b on {on} where a.{c} is distinct from b.{c}"
            ),
            "examples (key, A, B)": con.execute(
                f"select {keys}, a.{c}, b.{c} from da as a join db as b on {on} "
                f"where a.{c} is distinct from b.{c} order by all limit {limit}"
            ).fetchall(),
        }
    return out


def fingerprints(con, paths: list[str], columns: str) -> dict:
    # Per-block fingerprints (row count, sum of row hashes): a streaming aggregate, no spill (the EXCEPT ALL of
    # 123 M Eurostat rows filled the 75 GiB temp disk).
    return {
        r[0]: (r[1], r[2])
        for r in con.execute(
            f"select block_id, count(*), sum(hash(t)::hugeint)::varchar "
            f"from (select {columns} from {files(paths)}) as t group by block_id"
        ).fetchall()
    }


def compare_ab(con, a: dict, b: dict, blocks: list[str], sex_detail: bool = True) -> dict:
    """A vs B per table: fingerprints per block over the columns both write (series without sex_key, reported apart),
    then a column-level diff of the blocks that differ."""
    out = {}
    for name in OLD_TABLES:
        pa_, pb = paths_of(a[name], blocks), paths_of(b[name], blocks)
        if not pa_ or not pb:
            out[name] = {"missing": [len(pa_), len(pb)]}
            continue
        common = [c for c in columns_of(con, pa_) if c in set(columns_of(con, pb)) and c not in NOT_COMPARED]
        fingerprinted = [c for c in common if c != "sex_key"]
        fa, fb = fingerprints(con, pa_, ", ".join(fingerprinted)), fingerprints(con, pb, ", ".join(fingerprinted))
        differing = sorted(k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k))
        out[name] = {
            "rows": [sum(v[0] for v in fa.values()), sum(v[0] for v in fb.values())],
            "blocks": [len(fa), len(fb)],
            "blocks_differing": len(differing),
            "examples": differing[:8],
            "differing": differing,
            "compared_columns": len(fingerprinted),
        }
        if differing:
            out[name]["column_diff"] = column_diff(
                con, name, paths_of(a[name], differing), paths_of(b[name], differing)
            )
    pa_, pb = paths_of(a["series"], blocks), paths_of(b["series"], blocks)
    if pa_ and pb:
        out["series_sex_key_changed"] = con.execute(
            f"select count(*) from {files(pa_)} as a join {files(pb)} as b using (series_key) "
            "where a.sex_key is distinct from b.sex_key"
        ).fetchone()[0]
        bd, sl = paths_of(b.get("breakdown", {}), blocks), paths_of(b.get("breakdown_slot", {}), blocks)
        if sex_detail and bd and sl:
            slot_code = "case sl.slot " + " ".join(f"when {n} then bd.slot_{n}_code" for n in range(1, 9)) + " end"
            out["series_sex_key (A, B, block has a sex slot, sex code, series, blocks)"] = con.execute(
                f"""with sl as (select block_id, min(slot) as slot from {files(sl)} where promoted_to = 'sex'
                    group by block_id)
                select a.sex_key, b.sex_key, sl.slot is not null, {slot_code}, count(*), count(distinct b.block_id)
                from {files(pa_)} as a join {files(pb)} as b using (series_key)
                left join {files(bd)} as bd on b.block_id = bd.block_id and b.breakdown_sk = bd.breakdown_sk
                left join sl on b.block_id = sl.block_id
                where a.sex_key is distinct from b.sex_key group by all order by 5 desc limit 40"""
            ).fetchall()
        else:
            out["series_sex_key (A, B, series)"] = con.execute(
                f"select a.sex_key, b.sex_key, count(*) from {files(pa_)} as a join {files(pb)} as b "
                "using (series_key) where a.sex_key is distinct from b.sex_key group by all order by 3 desc limit 15"
            ).fetchall()
    return out


def breakdown_checks(con, b: dict, blocks: list[str]) -> dict:
    s, bd = paths_of(b["series"], blocks), paths_of(b["breakdown"], blocks)
    sl, mb = paths_of(b["breakdown_slot"], blocks), paths_of(b["breakdown_member"], blocks)
    if not (s and bd):
        return {"missing": True}
    con.execute(f"create or replace temp table s as select * from {files(s)}")
    con.execute(f"create or replace temp table bd as select * from {files(bd)}")
    for short, paths, name in (("sl", sl, "breakdown_slot"), ("mb", mb, "breakdown_member")):
        if paths:
            con.execute(f"create or replace temp table {short} as select * from {files(paths)}")
        else:
            columns = ", ".join(f"cast(null as {kind}) as {column}" for column, kind in obs.TABLES[name]["columns"])
            con.execute(f"create or replace temp table {short} as select {columns} where false")
    one = lambda q: con.execute(q).fetchone()  # noqa: E731
    out = {
        "series, breakdown, slot, member rows": one(
            "select (select count(*) from s), (select count(*) from bd), (select count(*) from sl), (select count(*) from mb)"
        ),
        "series_without_breakdown_row": one("select count(*) from s anti join bd using (block_id, breakdown_sk)")[0],
        "breakdown_rows_without_series": one(
            "select count(*) from bd anti join (select distinct block_id, breakdown_sk from s) using (block_id, breakdown_sk)"
        )[0],
        "breakdown_sk_null_in_series": one("select count(*) from s where breakdown_sk is null")[0],
        "breakdown_sk_repeated_across_blocks": one("select count(*) - count(distinct breakdown_sk) from bd")[0],
        "grain_series_key_vs_measure_geo_sk": one(
            "select count(*), count(distinct series_key), count(distinct (block_id, measure_key, geography_key "
            "|| case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end, breakdown_sk)) from s"
        ),
        "max_slots_per_block": one(
            "select coalesce(max(n), 0) from (select block_id, count(*) as n from sl group by 1)"
        )[0],
        "member_label_share": one("select round(avg(case when label is not null then 1 else 0 end), 3) from mb")[0],
        "slot_label_share": one(
            "select round(avg(case when dimension_label is not null then 1 else 0 end), 3) from sl"
        )[0],
        "blocks_without_slot_file": len([x for x in blocks if x in b["breakdown"] and x not in b["breakdown_slot"]]),
        "breakdown_sex_age (sex, age, combinations)": con.execute(
            "select sex_key in ('_Z', '_T', '_X') as sex_special, sex_key, age_key in ('_Z', '_T', '_X') as age_special, "
            "count(*) from bd group by sex_key, age_key order by 4 desc limit 12"
        ).fetchall(),
        "member_promotion (promoted_to, match_type, members)": con.execute(
            "select promoted_to, match_type, count(*) from mb where promoted_to is not null group by all order by 1, 3 desc"
        ).fetchall(),
        "blocks_with_agedef_reach": one(
            "select count(distinct block_id) from mb where dimension_id = 'agedef' and code = 'REACH'"
        )[0],
        "none_rows": one("select count(*) from bd where slot_1_code is null")[0],
    }
    return out


def legacy_read(cat, con, source: str, sample_blocks: list[str], extra: list[str]) -> dict:
    from pyiceberg.expressions import In

    table = cat.load_table((NS, f"{source}_series"))
    fields = [f.name for f in table.schema().fields]
    wanted = [*extra, *sample_blocks[:2]]
    data = table.scan(
        row_filter=In("block_id", wanted), selected_fields=("block_id", "breakdown_json", "breakdown_sk")
    ).to_arrow()
    rows = data.to_pylist()
    py = {
        "extra_rows": sum(1 for r in rows if r["block_id"] in extra),
        "extra_with_json_and_no_sk": sum(
            1 for r in rows if r["block_id"] in extra and r["breakdown_json"] and r["breakdown_sk"] is None
        ),
        "new_rows": sum(1 for r in rows if r["block_id"] not in extra),
        "new_with_sk_and_no_json": sum(
            1
            for r in rows
            if r["block_id"] not in extra and r["breakdown_json"] is None and r["breakdown_sk"] is not None
        ),
    }
    ext = ", ".join("'" + b + "'" for b in extra) or "''"
    dk = con.execute(
        f"select count(*), count(*) filter (where block_id in ({ext})), count(breakdown_json) filter (where block_id in ({ext})), "
        f"count(breakdown_sk) filter (where block_id in ({ext})), count(breakdown_json) filter (where block_id not in ({ext})), "
        f"count(breakdown_sk) filter (where block_id not in ({ext})) from r2.{NS}.{source}_series"
    ).fetchone()
    return {
        "schema": fields,
        "pyiceberg": py,
        "duckdb (rows, extra rows, extra json, extra sk, new json, new sk)": dk,
    }


def prod_keys(con, cat, source: str, blocks: list[str], a: dict, b: dict) -> dict:
    """ops/gold_keys.py fingerprints (rows, keys, xor and sum of the key hashes) per block of production, run A and run
    B, read from the blocks' files by path (no table scan), compared block by block."""
    prod_state = {
        t: et.state(cat.load_table(("gold", f"{source}_{t}")), "block_id") for t in ("series", "observations")
    }
    out = {}
    for table, key in (("series", "series_key"), ("observations", gk.FACT_KEY)):
        name = f"{source}_{table}"
        measured = {}
        for side, state in (("production", prod_state[table]), ("A", a[table]), ("B", b[table])):
            paths = paths_of(state, blocks)
            measured[side] = {
                "block_column": "block_id",
                "blocks_selected": sorted(blocks),
                "measured_at": side,
                "tables": {name: gk.measure(con, files(paths), key, None, "block_id", table == "series")},
            }
        b_vs_p = gk.compare(measured["production"], measured["B"])
        a_vs_p = gk.compare(measured["production"], measured["A"])
        out[table] = {
            "blocks": len(blocks),
            "differences_B_vs_production": len(b_vs_p),
            "differences_A_vs_production": len(a_vs_p),
            "first": b_vs_p[:5],
            "keys": (measured["B"]["tables"][name].get("total") or {}).get("keys"),
        }
    return out


def remap_test(cat, source: str, blocks: list[str], b: dict, con) -> dict:
    """A changed map row must rebuild exactly the blocks that hold its code: plan() with one row changed."""
    with tempfile.TemporaryDirectory() as directory:
        _, geo_map = obs.export_lookups(cat, source, Path(directory))
        _, promotion = obs.export_promotion(cat, source, Path(directory))
    mb = paths_of(b["breakdown_member"], blocks)
    held = con.execute(
        f"select block_id, dimension_id, code from {files(mb)} where promoted_to is not null and match_type = 'exact'"
    ).fetchall()
    if not held:
        return {"skipped": "no exact promoted member in the sample"}
    count: dict[tuple, set] = {}
    for block, dimension, code in held:
        scope = block if promotion["scoped"] else None
        count.setdefault((scope, dimension, code), set()).add(block)
    key = max(count, key=lambda k: len(count[k]))
    to, value, _ = promotion["rows"][key]
    changed = {**promotion, "rows": {**promotion["rows"], key: (to, value, "broader")}, "digest": "changed"}
    digest = obs.model_digest(source)
    only = {x.upper() for x in blocks}
    same = obs.plan(
        cat,
        source,
        digest,
        geo_map,
        NS,
        (NS, obs.REJECTED[1]),
        only,
        create=False,
        promotion={**promotion, "digest": "x"},
    )
    moved = obs.plan(cat, source, digest, geo_map, NS, (NS, obs.REJECTED[1]), only, create=False, promotion=changed)
    return {
        "row_changed": [*key, value, "exact -> broader"],
        "blocks_holding_it": len(count[key]),
        "plan_unchanged_map (todo, remapped_promotion)": [len(same["todo"]), same["remapped_promotion"]],
        "plan_changed_map (todo, remapped_promotion)": [len(moved["todo"]), moved["remapped_promotion"]],
        "exact_match": moved["remapped_promotion"] == len(count[key]) and same["remapped_promotion"] == 0,
    }


# ---- storage variants ----


def sql_of(model: str) -> str:
    return (ENTITY_DIR / f"{model}.sql").read_text(encoding="utf-8")


UNORDERED = re.sub(r"\norder by c\.breakdown_sk, s\.measure_key, s\.geography_key\s*$", "\n", sql_of("gold_series"))
OLD_SERIES = Path(SWAPPED["gold_series"]).read_text(encoding="utf-8")


def timed_copy(
    views: dict[str, str], sql: str, target: Path, memory: str = "4GB", prepare: dict | None = None
) -> tuple[float, int, int]:
    con = duckdb.connect()
    try:
        con.execute(
            f"SET memory_limit = '{memory}'; SET preserve_insertion_order = false; SET temp_directory = '{TMP / 'duck'}'"
        )
        for name, path in views.items():
            con.execute(f"create view {name} as select * from read_parquet('{path}')")
        for name, model in (prepare or {}).items():
            con.execute(f"create temp table {name} as {sql_of(model)}")
        started = time.monotonic()
        con.execute(f"copy ({sql}) to '{target}' (format parquet, compression zstd, row_group_size {obs.ROW_GROUP})")
        seconds = time.monotonic() - started
        rows = con.execute(f"select count(*) from read_parquet('{target}')").fetchone()[0]
    finally:
        con.close()
    return seconds, target.stat().st_size, rows


def variants(cat, plan_: dict, a_states: dict, a_built: dict, b_built: dict, promo_paths: dict) -> dict:
    out: dict[str, dict] = {}
    rows = []
    box = time.monotonic() + 25 * 60
    con = connect("6GB")
    for source, item in plan_.items():
        totals = {
            k: 0.0
            for k in (
                "series",
                "bytes_i",
                "bytes_ii",
                "bytes_iii",
                "t_i",
                "t_combos",
                "t_ii",
                "t_iii",
                "t_tables",
                "bytes_tables",
                "a_seconds",
                "b_seconds",
                "blocks",
            )
        }
        a_secs = {r["block"]: r.get("seconds", 0) for r in a_built.get(source, [])}
        b_secs = {r["block"]: r.get("seconds", 0) for r in b_built.get(source, [])}
        for block in item["sample"]:
            if time.monotonic() > box or time.monotonic() > DEADLINE - 120 * 60:
                break
            ao, as_ = paths_of(a_states[source]["observations"], [block]), paths_of(a_states[source]["series"], [block])
            if not ao or not as_ or block not in a_secs or block not in b_secs:
                continue
            work = Path(tempfile.mkdtemp(dir=TMP))
            try:
                build = work / "build.parquet"
                con.execute(
                    f"""copy (select o.measure_key, o.geography_key, s.geography_source_code, s.breakdown_json,
                        s.breakdown_label_json, o.source_system, o.block_id, o.frequency, s.unit_key as unit_code,
                        s.is_total, o.date_key, o.source_version, o.raw_sha256,
                        case s.sex_key when '_T' then 'T' when '_Z' then null else s.sex_key end as sex_code
                        from {files(ao)} as o join {files(as_)} as s using (series_key))
                        to '{build}' (format parquet, compression zstd)"""
                )
                t_i, b_i, n = timed_copy({"build": str(build)}, OLD_SERIES, work / "i.parquet")
                combos = work / "combinations.parquet"
                t_c, _, _ = timed_copy(
                    {"build": str(build), **promo_paths[source]}, sql_of(obs.COMBINATIONS["model"]), combos
                )
                t_ii, b_ii, _ = timed_copy(
                    {"build": str(build), "combinations": str(combos)}, UNORDERED, work / "ii.parquet"
                )
                t_iii, b_iii, _ = timed_copy(
                    {"build": str(build), "combinations": str(combos)}, sql_of("gold_series"), work / "iii.parquet"
                )
                t_t, b_t = 0.0, 0
                for name in NEW_TABLES:
                    views = {"combinations": str(combos), **promo_paths[source]}
                    prepare = {"breakdown_labels": obs.LABELS} if obs.TABLES[name].get("labels") else None
                    t, b_, _ = timed_copy(
                        views, sql_of(obs.TABLES[name]["model"]), work / f"{name}.parquet", prepare=prepare
                    )
                    t_t += t
                    b_t += b_
                row = {
                    "source": source,
                    "block": block,
                    "series": n,
                    "bytes_i": b_i,
                    "bytes_ii": b_ii,
                    "bytes_iii": b_iii,
                    "t_i": round(t_i, 2),
                    "t_combos": round(t_c, 2),
                    "t_ii": round(t_ii, 2),
                    "t_iii": round(t_iii, 2),
                    "t_tables": round(t_t, 2),
                    "bytes_tables": b_t,
                    "a_seconds": a_secs[block],
                    "b_seconds": b_secs[block],
                }
                rows.append(row)
                for k in totals:
                    totals[k] += 1 if k == "blocks" else row[k]
            except Exception as exc:  # report and continue
                print(f"variant {source} {block}: {type(exc).__name__}: {exc}", flush=True)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        if not totals["blocks"]:
            continue
        a_time = totals["a_seconds"]
        var_time = {
            "i_today": a_time,
            "ii_unordered": a_time - totals["t_i"] + totals["t_combos"] + totals["t_ii"] + totals["t_tables"],
            "iii_ordered": a_time - totals["t_i"] + totals["t_combos"] + totals["t_iii"] + totals["t_tables"],
        }
        out[source] = {
            "blocks": int(totals["blocks"]),
            "series": int(totals["series"]),
            "bytes_per_series_row (i, ii, iii)": [
                round(totals[k] / totals["series"], 2) for k in ("bytes_i", "bytes_ii", "bytes_iii")
            ],
            "series_projection_seconds (i, ii, iii)": [round(totals[k], 1) for k in ("t_i", "t_ii", "t_iii")],
            "new_steps_seconds (combinations, three tables)": [
                round(totals["t_combos"], 1),
                round(totals["t_tables"], 1),
            ],
            "breakdown_tables_bytes": int(totals["bytes_tables"]),
            "block_seconds_run_A_total": round(a_time, 1),
            "block_seconds_run_B_total": round(totals["b_seconds"], 1),
            "block_time_vs_today (i, ii, iii)": [
                round(var_time[k] / a_time, 3) for k in ("i_today", "ii_unordered", "iii_ordered")
            ]
            if a_time
            else None,
            "run_B_vs_A_block_time": round(totals["b_seconds"] / a_time, 3) if a_time else None,
        }
    con.close()
    log("variant rows", rows)
    return out


# ---- the largest dataset, built by production code ----

PEAK = (
    "import resource, subprocess, sys; p = subprocess.run([sys.executable, *sys.argv[1:]]); "
    "print('PEAK_RSS_MB', resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024); sys.exit(p.returncode)"
)


def peak_run(cmd: list[str], env: dict | None = None) -> tuple[dict, int, float]:
    """A builder run in its own process tree: its result line, the peak RSS of its processes (the largest of the
    run's processes, workers included) and its minutes."""
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-c", PEAK, *cmd], capture_output=True, text=True, env={**os.environ, **(env or {})}
    )
    peak = [int(ln.split()[1]) for ln in proc.stdout.splitlines() if ln.startswith("PEAK_RSS_MB")]
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{") and '"operation"' in ln]
    out = json.loads(lines[-1]) if lines else {"error": proc.stderr[-1500:], "exit": proc.returncode}
    return out, (peak[0] if peak else -1), round((time.monotonic() - started) / 60, 1)


def naio_check(cat, con) -> dict:
    """NAIO_10_FCP_U4 (11.06 M series, the largest dataset by combinations) built by main's code (A) and this branch's
    (B) into the scratch, each as production runs it (a block above BIG_ROWS alone with 10 GB, else in the pool with
    4 GB and once more alone on failure): result, minutes, phases, peak RSS, and its keys against production."""
    silver = obs.silver_blocks(cat, "eurostat").get(NAIO, {})
    out: dict = {"silver_rows": silver.get("rows"), "silver_bytes": silver.get("bytes")}
    out["built_alone_in_production"] = bool(silver) and silver["rows"] > obs.BIG_ROWS
    base = ["--source", "eurostat", "--minutes", "200", "--only", NAIO]
    dump = TMP / "naio_a.json"
    for m, path in SWAPPED.items():
        (ENTITY_DIR / f"{m}.sql").write_text(Path(path).read_text(encoding="utf-8"), encoding="utf-8")
    try:
        a, a_peak, a_min = peak_run(["-m", "dev.old_observations", *base, "--trial", NS2], {"P4_DUMP": str(dump)})
    finally:
        for m in SWAPPED:
            subprocess.run(["git", "checkout", "--", str(ENTITY_DIR / f"{m}.sql")], check=False)
    b, b_peak, b_min = peak_run(["-m", "warehouse.observations", *base, "--trial", NS])
    built_a = json.loads(dump.read_text()) if dump.exists() else []
    out["A (result, built, failed, minutes, peak MB)"] = [
        a.get("result"),
        a.get("built"),
        a.get("failed"),
        a_min,
        a_peak,
    ]
    out["B (result, built, failed, minutes, peak MB)"] = [
        b.get("result"),
        b.get("built"),
        b.get("failed"),
        b_min,
        b_peak,
    ]
    out["A block"] = [{k: r.get(k) for k in ("seconds", "phases", "rows", "series")} for r in built_a]
    out["B summary"] = summary_brief(b)
    out["A errors"] = a.get("error") or a.get("failed_blocks")
    out["B errors"] = b.get("error") or b.get("failed_blocks")
    try:
        a_st = states(cat, "eurostat", OLD_TABLES, NS2)
        b_st = states(cat, "eurostat", (*OLD_TABLES, *NEW_TABLES))
        b_series = b_st["series"].get(NAIO, {})
        out["B rows (series, breakdown)"] = [b_series.get("rows"), b_st["breakdown"].get(NAIO, {}).get("rows")]
        out["bytes (series A, series B, breakdown B)"] = [
            a_st["series"].get(NAIO, {}).get("bytes"),
            b_series.get("bytes"),
            b_st["breakdown"].get(NAIO, {}).get("bytes"),
        ]
        if NAIO in a_st["series"] and NAIO in b_st["series"]:
            out["keys vs production"] = prod_keys(con, cat, "eurostat", [NAIO], a_st, b_st)
    except Exception as exc:
        out["keys error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    return out


# ---- projections ----


def production_totals(cat, source: str) -> dict:
    state = et.state(cat.load_table(("gold", f"{source}_series")), "block_id")
    return {
        "series_total": sum(h["rows"] for h in state.values()),
        "series_bytes_total": sum(h["bytes"] for h in state.values()),
        "blocks_total": len(state),
    }


def projections(cat, source_plan: dict, b_built: list[dict], var: dict, big: dict, b_bytes: dict) -> dict:
    silver = source_plan["silver"]
    pts = [(silver[r["block"]]["bytes"], r["seconds"]) for r in b_built if r["block"] in silver and r.get("seconds")]
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    slope = sum((x - mx) * (y - my) for x, y in pts) / max(sum((x - mx) ** 2 for x, _ in pts), 1)
    intercept = my - slope * mx
    alone = {b for b, v in silver.items() if v["rows"] > obs.BIG_ROWS}
    est = {b: max(intercept + slope * v["bytes"], 1.0) for b, v in silver.items()}
    parallel = sum(t for b, t in est.items() if b not in alone)
    serial_fit = sum(t for b, t in est.items() if b in alone)
    serial_rule = sum(silver[b]["bytes"] / obs.SERIAL_BYTES_PER_MINUTE * 60 for b in alone)
    budget = 285 * 60
    runs_fit = (parallel / 3 + serial_fit) / budget
    runs_rule = (parallel / 3 + serial_rule) / budget
    series_total, series_bytes = big["series_total"], big["series_bytes_total"]
    ratio = None
    if var.get("bytes_per_series_row (i, ii, iii)"):
        i, _, iii = var["bytes_per_series_row (i, ii, iii)"]
        ratio = iii / i
    per_combo = b_bytes["breakdown"] / max(b_bytes["combinations"], 1)
    members_per_block = (b_bytes["breakdown_member"] + b_bytes["breakdown_slot"]) / max(b_bytes["blocks"], 1)
    combos_total = 168_900_000  # probe 48228290287 (A): distinct combinations of all Eurostat datasets
    growth_series = series_bytes * (ratio - 1) if ratio else None
    growth_breakdown = combos_total * per_combo
    growth_members = members_per_block * big["blocks_total"]
    total = (growth_series or 0) + growth_breakdown + growth_members
    return {
        "eurostat_blocks_in_silver": len(silver),
        "eurostat_silver_bytes": sum(v["bytes"] for v in silver.values()),
        "blocks_built_alone (silver rows > BIG_ROWS)": len(alone),
        "fit (seconds = a + b * silver bytes) from run B sample": [round(intercept, 2), slope, n],
        "worker_minutes (parallel blocks, alone fit, alone 6 MB/min rule)": [
            round(parallel / 60),
            round(serial_fit / 60),
            round(serial_rule / 60),
        ],
        "full_budget_runs (fit, 6 MB/min rule for blocks alone)": [round(runs_fit, 2), round(runs_rule, 2)],
        "gate_more_than_six_runs": max(runs_fit, runs_rule) > 6,
        "series_rows_and_bytes_today": [series_total, series_bytes],
        "series_bytes_ratio_new_over_today": round(ratio, 4) if ratio else None,
        "growth_gb (series, breakdown at 168.9 M combinations, slot+member)": [
            round((growth_series or 0) / 1e9, 2),
            round(growth_breakdown / 1e9, 2),
            round(growth_members / 1e9, 2),
        ],
        "breakdown_bytes_per_combination": round(per_combo, 2),
        "growth_gb_total": round(total / 1e9, 2),
        "gate_above_3gb_owner": total > 3e9,
        "gate_above_8gb_architect": total > 8e9,
    }


def main() -> int:  # noqa: C901 - one trial, step by step
    global TMP
    tmp = Path("/mnt/p4trial")
    try:
        subprocess.run(["sudo", "mkdir", "-p", str(tmp)], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), str(tmp)], check=True)
    except Exception:
        tmp = Path(tempfile.mkdtemp(prefix="p4trial"))
    TMP = tmp
    (TMP / "duck").mkdir(parents=True, exist_ok=True)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = str(TMP / "duck")
    cat, client = catalog(), s3()
    obs.annotate = lambda *a, **k: None
    new_sql = {m: (ENTITY_DIR / f"{m}.sql").read_text(encoding="utf-8") for m in SWAPPED}
    result: dict = {}
    try:
        before = {NS: cleanup(cat, client), NS2: cleanup(cat, client, NS2)}
        maps = patch_maps_branch(cat)
        plan_ = sample(cat)
        note(
            "p4 1 sample",
            {
                "maps": maps,
                "cleanup_before": before,
                "digest_new": {s: obs.model_digest(s) for s in plan_},
                **{
                    s: {
                        "sample": len(v["sample"]),
                        "extra": len(v["extra"]),
                        "same_version": len(v["same_version"]),
                        "silver_rows": sum(v["silver"][b]["rows"] for b in v["sample"]),
                        "blocks_in_silver": v.get("blocks_in_silver"),
                        "blocks_same_version": v.get("blocks_same_version"),
                        "production_table": v.get("production_table", True),
                    }
                    for s, v in plan_.items()
                },
            },
        )
        log("p4 sample blocks", {s: {"sample": v["sample"], "extra": v["extra"]} for s, v in plan_.items()})
        # run A: main's code and SQL
        a_runs, a_built = {}, {}
        for m, path in SWAPPED.items():
            (ENTITY_DIR / f"{m}.sql").write_text(Path(path).read_text(encoding="utf-8"), encoding="utf-8")
        try:
            for source, item in plan_.items():
                out, built = run_old(source, [*item["sample"], *item["extra"]])
                a_runs[source], a_built[source] = summary_brief(out), built
                print(f"run A {source}: {a_runs[source]} at {minutes()} min", flush=True)
        finally:
            for m, text in new_sql.items():
                (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        a_states = {s: states(cat, s, OLD_TABLES) for s in plan_}
        # run B: this branch, sample only; B2 again
        b_runs, b_built, b2_runs = {}, {}, {}
        for source, item in plan_.items():
            out, built = run_new(source, item["sample"])
            b_runs[source], b_built[source] = summary_brief(out), built
            print(f"run B {source}: {b_runs[source]} at {minutes()} min", flush=True)
            b2_runs[source] = summary_brief(run_new(source, item["sample"])[0])
        b_states = {s: states(cat, s, (*OLD_TABLES, *NEW_TABLES)) for s in plan_}
        note(
            "p4 2 runs (A main, B branch, B2 again)",
            {
                s: {
                    "A": {
                        k: a_runs[s].get(k)
                        for k in ("result", "built", "rows", "series", "rejected", "failed", "minutes")
                    },
                    "B": {
                        k: b_runs[s].get(k)
                        for k in ("result", "built", "rows", "series", "combinations", "rejected", "failed", "minutes")
                    },
                    "B2 (result, todo, remapped geo, remapped promotion)": [
                        b2_runs[s].get(k) for k in ("result", "todo", "remapped_geography", "remapped_promotion")
                    ],
                }
                for s in plan_
            },
        )
        log("p4 runs full", {"A": a_runs, "B": b_runs, "B2": b2_runs})
        # checks
        con = connect("8GB")
        checks, bchecks = {}, {}
        for source, item in plan_.items():
            checks[source] = compare_ab(con, a_states[source], b_states[source], item["sample"])
            bchecks[source] = breakdown_checks(con, b_states[source], item["sample"])
        log("p4 A vs B", checks)
        # determinism: A2 (main again) and B' (branch again) into NS2 for the blocks where A and B differ
        diff_blocks = {
            s_: sorted({x for t in OLD_TABLES for x in checks[s_].get(t, {}).get("differing", [])}) for s_ in plan_
        }
        det: dict = {}
        for m, path in SWAPPED.items():
            (ENTITY_DIR / f"{m}.sql").write_text(Path(path).read_text(encoding="utf-8"), encoding="utf-8")
        try:
            for source, blocks in diff_blocks.items():
                if blocks:
                    det.setdefault(source, {})["A2 run"] = summary_brief(run_old(source, blocks, NS2)[0])
        finally:
            for m, text in new_sql.items():
                (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        for source, blocks in diff_blocks.items():
            if not blocks:
                continue
            try:  # a failed determinism check is reported, not the end of the trial
                a2 = states(cat, source, OLD_TABLES, NS2)
                det[source]["A vs A2 (main twice)"] = compare_ab(con, a_states[source], a2, blocks, sex_detail=False)
                det[source]["B' run"] = summary_brief(run_new(source, blocks, NS2)[0])
                b3 = states(cat, source, (*OLD_TABLES, *NEW_TABLES), NS2)
                det[source]["B vs B' (branch twice)"] = compare_ab(
                    con, b_states[source], b3, blocks, sex_detail=False
                )
            except Exception as exc:
                det.setdefault(source, {})["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
        log("p4 determinism (A vs A2, B vs B')", det)
        note(
            "p4 2b A vs B columns",
            {
                s_: {
                    t: {
                        "blocks_differing": checks[s_].get(t, {}).get("blocks_differing"),
                        "columns (rows, blocks)": {
                            c: [v["rows"], v["blocks"]]
                            for c, v in checks[s_].get(t, {}).get("column_diff", {}).get("columns", {}).items()
                        },
                        "only A/B": [
                            checks[s_].get(t, {}).get("column_diff", {}).get(k) for k in ("only_in_A", "only_in_B")
                        ],
                        "A vs A2 differing blocks": det.get(s_, {})
                        .get("A vs A2 (main twice)", {})
                        .get(t, {})
                        .get("blocks_differing"),
                        "B vs B' differing blocks": det.get(s_, {})
                        .get("B vs B' (branch twice)", {})
                        .get(t, {})
                        .get("blocks_differing"),
                    }
                    for t in OLD_TABLES
                    if checks[s_].get(t, {}).get("blocks_differing")
                }
                | {
                    "sex_key changed": checks[s_].get("series_sex_key_changed"),
                    "sex (A, B, sex slot, code, series, blocks)": checks[s_].get(
                        "series_sex_key (A, B, block has a sex slot, sex code, series, blocks)", []
                    )[:8],
                }
                for s_ in plan_
            },
        )
        keys = {}
        for source, item in plan_.items():
            same = sorted(b for b in item["sample"] if b in item["same_version"] and b in b_states[source]["series"])
            if same:
                try:
                    keys[source] = prod_keys(con, cat, source, same, a_states[source], b_states[source])
                except Exception as exc:
                    keys[source] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        note(
            "p4 3 keys: A vs B and B vs production",
            {
                s: {
                    "A_vs_B (A rows, B rows, A-B, B-A)": {t: checks[s].get(t) for t in OLD_TABLES},
                    "sex_key_changed_series": checks[s].get("series_sex_key_changed"),
                    "B_vs_production (blocks, differences B, differences A, keys)": {
                        t: [v["blocks"], v["differences_B_vs_production"], v["differences_A_vs_production"], v["keys"]]
                        if isinstance(v, dict) and "blocks" in v
                        else v
                        for t, v in keys.get(s, {}).items()
                    },
                }
                for s in plan_
            },
        )
        log("p4 production keys", keys)
        legacy = {}
        gcon = gk.connect()
        for source in BIG:
            try:
                legacy[source] = legacy_read(cat, gcon, source, plan_[source]["sample"], plan_[source]["extra"])
            except Exception as exc:
                legacy[source] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        gcon.close()
        note("p4 4 breakdown tables and legacy columns", {"checks": bchecks, "legacy": legacy})
        remaps = {}
        for source in ("eurostat", "gus_bdl", "gus_dbw", "who"):
            if source in plan_:
                try:
                    remaps[source] = remap_test(cat, source, plan_[source]["sample"], b_states[source], con)
                except Exception as exc:
                    remaps[source] = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        con.close()
        note(
            "p4 5 remap and match counts",
            {
                "remap": remaps,
                "series_by_age_match": {s: b_runs[s].get("series_by_age_match") for s in plan_},
                "series_by_sex_match": {s: b_runs[s].get("series_by_sex_match") for s in plan_},
                "time_share_new_steps (breakdown phase / block seconds, run B)": {
                    s: round(
                        sum(r.get("phases", {}).get("breakdown", 0) for r in b_built[s])
                        / max(sum(r.get("seconds", 0) for r in b_built[s]), 1),
                        4,
                    )
                    for s in plan_
                },
            },
        )
        # storage variants
        promo_paths = {}
        lookups_dir = TMP / "lookups"
        lookups_dir.mkdir(exist_ok=True)
        eurostat_lookups = {}
        for source in plan_:
            d = lookups_dir / source
            d.mkdir(exist_ok=True)
            promo_paths[source], _ = obs.export_promotion(cat, source, d)
            if source == "eurostat":
                eurostat_lookups, _ = obs.export_lookups(cat, source, d)
        var = variants(cat, plan_, a_states, a_built, b_built, promo_paths)
        note("p4 6 storage variants of _series", var)
        # the largest dataset, built by production code (A main, B branch)
        con = connect("8GB")
        naio = naio_check(cat, con)
        con.close()
        note("p4 7 largest dataset NAIO_10_FCP_U4 by production code", naio)
        big = {"eurostat": production_totals(cat, "eurostat")}
        # projections (Eurostat)
        bt = {name: 0 for name in NEW_TABLES}
        for name in NEW_TABLES:
            bt[name] = sum(
                h["bytes"] for b, h in b_states["eurostat"][name].items() if b in plan_["eurostat"]["sample"]
            )
        bt["combinations"] = sum(
            h["rows"] for b, h in b_states["eurostat"]["breakdown"].items() if b in plan_["eurostat"]["sample"]
        )
        bt["blocks"] = len([b for b in plan_["eurostat"]["sample"] if b in b_states["eurostat"]["breakdown"]])
        if naio.get("B rows (series, breakdown)", [None, None])[1]:  # the largest dataset weighs the bytes
            bt["combinations"] += naio["B rows (series, breakdown)"][1]
            bt["breakdown"] += naio["bytes (series A, series B, breakdown B)"][2] or 0
        result["projection"] = projections(
            cat, plan_["eurostat"], b_built["eurostat"], var.get("eurostat", {}), big["eurostat"], bt
        )
        note("p4 8 Eurostat projection", result["projection"])
    except Exception:
        note("p4 trial failed", {"traceback": traceback.format_exc()[-3000:], "minutes": minutes()}, "error")
        raise
    finally:
        for m, text in new_sql.items():
            (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        note(
            "p4 9 cleanup",
            {"cleanup": {NS: cleanup(cat, client), NS2: cleanup(cat, client, NS2)}, "minutes": minutes()},
        )
        shutil.rmtree(TMP, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
