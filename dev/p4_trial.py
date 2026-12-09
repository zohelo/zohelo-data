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
import resource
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
SWAPPED = {"gold_series": "dev/old_gold_series.sql", "gold_gus_bdl_build": "dev/old_gold_gus_bdl_build.sql"}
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


def connect(memory: str = "8GB"):
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{memory}'; SET preserve_insertion_order = false")
    con.execute(f"SET temp_directory = '{TMP / 'duck'}'")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def cleanup(cat, client) -> dict:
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
    with contextlib.suppress(Exception):
        cat.drop_namespace(NS)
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


# ---- sample ----


def prod_silver(cat, source: str) -> dict[str, str]:
    """Block -> the Silver recipe of its production gold.<source>_series file."""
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
            out[source] = {"sample": sorted(silver), "extra": [], "same_version": same, "silver": silver}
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


def run_old(source: str, blocks: list[str]) -> tuple[dict, list[dict]]:
    dump = TMP / f"a_{source}.json"
    dump.unlink(missing_ok=True)
    cmd = [sys.executable, "-m", "dev.old_observations", "--source", source, "--trial", NS, "--minutes", "110"]
    proc = subprocess.run(
        [*cmd, "--only", *blocks], env={**os.environ, "P4_DUMP": str(dump)}, capture_output=True, text=True
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{") and '"operation"' in ln]
    if not lines:
        raise RuntimeError(f"run A {source} printed no result (exit {proc.returncode}): {proc.stderr[-2000:]}")
    built = json.loads(dump.read_text()) if dump.exists() else []
    return json.loads(lines[-1]), built


def run_new(source: str, blocks: list[str]) -> tuple[dict, list[dict]]:
    captured: list[dict] = []
    original = obs.coverage

    def coverage(source_, p, built, removed):
        captured.extend(built)
        return original(source_, p, built, removed)

    obs.coverage = coverage
    try:
        out = obs.run(["--source", source, "--trial", NS, "--minutes", "110", "--only", *blocks])
    finally:
        obs.coverage = original
    return out, captured


def states(cat, source: str, tables) -> dict:
    out = {}
    for name in tables:
        try:
            out[name] = et.state(cat.load_table((NS, f"{source}_{name}")), "block_id")
        except Exception:
            out[name] = {}
    return out


def paths_of(state: dict, blocks) -> list[str]:
    return [p for b in blocks for p in state.get(b, {}).get("paths", [])]


# ---- checks ----


def compare_ab(con, a: dict, b: dict, blocks: list[str]) -> dict:
    out = {}
    for name, columns in (
        ("observations", "*"),
        ("measures", "*"),
        ("geography", "*"),
        (
            "series",
            "series_key, measure_key, geography_key, source_system, block_id, frequency, unit_key, is_total, "
            "first_date, last_date, points, geography_source_code, source_version, raw_sha256",
        ),
    ):
        pa_, pb = paths_of(a[name], blocks), paths_of(b[name], blocks)
        if not pa_ or not pb:
            out[name] = {"missing": [len(pa_), len(pb)]}
            continue

        # Per-block fingerprints (row count, sum of row hashes): a streaming aggregate, no spill (the EXCEPT ALL of
        # 123 M Eurostat rows filled the 75 GiB temp disk).
        def prints(paths):
            return {
                r[0]: (r[1], r[2])
                for r in con.execute(
                    f"select block_id, count(*), sum(hash(t)::hugeint)::varchar "
                    f"from (select {columns} from {files(paths)}) as t group by block_id"
                ).fetchall()
            }

        fa, fb = prints(pa_), prints(pb)
        differing = sorted(k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k))
        out[name] = {
            "rows": [sum(v[0] for v in fa.values()), sum(v[0] for v in fb.values())],
            "blocks": [len(fa), len(fb)],
            "blocks_differing": len(differing),
            "examples": differing[:5],
        }
    pa_, pb = paths_of(a["series"], blocks), paths_of(b["series"], blocks)
    if pa_ and pb:
        out["series_sex_key (A, B, series)"] = con.execute(
            f"select a.sex_key, b.sex_key, count(*) from {files(pa_)} as a join {files(pb)} as b using (series_key) "
            "where a.sex_key is distinct from b.sex_key group by all order by 3 desc limit 15"
        ).fetchall()
        out["series_sex_key_changed"] = con.execute(
            f"select count(*) from {files(pa_)} as a join {files(pb)} as b using (series_key) "
            "where a.sex_key is distinct from b.sex_key"
        ).fetchone()[0]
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
    box = time.monotonic() + 40 * 60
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


# ---- largest datasets ----


def largest(cat, client, source: str, promo_paths: dict, lookups: dict, budget_minutes: float, top: int = 20) -> dict:
    state = et.state(cat.load_table(("gold", f"{source}_series")), "block_id")
    ordered = sorted(((h["rows"], b, h) for b, h in state.items() if h["paths"]), reverse=True)
    box = time.monotonic() + budget_minutes * 60
    results = []
    settled = False
    for series, block, held in ordered:
        found = sorted((r["combinations"] for r in results), reverse=True)
        if len(found) >= top and series < found[top - 1]:
            settled = True
            break
        if time.monotonic() > box or time.monotonic() > DEADLINE - 25 * 60:
            break
        work = Path(tempfile.mkdtemp(dir=TMP))
        try:
            uri = held["paths"][0]
            bucket, key = uri.removeprefix("s3://").split("/", 1)
            local = work / "series.parquet"
            client.download_file(bucket, key, str(local))
            build = work / "build.parquet"
            con = duckdb.connect()
            con.execute(f"SET memory_limit = '10GB'; SET temp_directory = '{TMP / 'duck'}'")
            con.execute(
                f"copy (select *, unit_key as unit_code, first_date as date_key from read_parquet('{local}')) to '{build}' (format parquet, compression zstd)"
            )
            con.close()
            before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            combos = work / "combinations.parquet"
            t_c, b_c, n_c = timed_copy(
                {"build": str(build), **promo_paths}, sql_of(obs.COMBINATIONS["model"]), combos, memory="10GB"
            )
            t_s, b_s, _ = timed_copy(
                {"build": str(build), "combinations": str(combos)},
                sql_of("gold_series"),
                work / "s.parquet",
                memory="10GB",
            )
            t_t, b_t = 0.0, 0
            for name in NEW_TABLES:
                views = {"combinations": str(combos), **promo_paths}
                labels = obs.SOURCES[source].get("breakdown_labels", obs.LABELS) if source == "eurostat" else obs.LABELS
                if source == "eurostat":
                    views.update({k: lookups[k] for k in ("dims", "codes")})
                prepare = {"breakdown_labels": labels} if obs.TABLES[name].get("labels") else None
                t, b_, _ = timed_copy(
                    views, sql_of(obs.TABLES[name]["model"]), work / f"{name}.parquet", memory="10GB", prepare=prepare
                )
                t_t += t
                b_t += b_
            results.append(
                {
                    "block": block,
                    "series": series,
                    "combinations": n_c,
                    "series_per_combination": round(series / n_c, 2) if n_c else None,
                    "seconds (combinations, series projection, three tables)": [
                        round(t_c, 1),
                        round(t_s, 1),
                        round(t_t, 1),
                    ],
                    "bytes (series held, series new, breakdown tables)": [held["bytes"], b_s, b_t],
                    "max_rss_mb": round(max(before, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024),
                }
            )
            print(f"largest {source} {block}: {results[-1]}", flush=True)
        except Exception as exc:
            results.append(
                {
                    "block": block,
                    "series": series,
                    "combinations": 0,
                    "error": f"{type(exc).__name__}: {str(exc)[:300]}",
                }
            )
        finally:
            shutil.rmtree(work, ignore_errors=True)
    results.sort(key=lambda r: r["combinations"], reverse=True)
    return {
        "blocks_read": len(results),
        "top_settled": settled,
        "series_total": sum(h["rows"] for h in state.values()),
        "series_bytes_total": sum(h["bytes"] for h in state.values()),
        "blocks_total": len(state),
        "top": results[:top],
        "errors": [r for r in results if r.get("error")][:5],
    }


# ---- projections ----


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
        before = cleanup(cat, client)
        maps = patch_maps(cat)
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
        # largest datasets
        big = {}
        big["eurostat"] = largest(cat, client, "eurostat", promo_paths["eurostat"], eurostat_lookups, 70)
        big["gus_dbw"] = largest(cat, client, "gus_dbw", promo_paths["gus_dbw"], {}, 20)
        log("p4 largest full", big)
        note(
            "p4 7 largest datasets by combinations",
            {
                s: {
                    "settled": v["top_settled"],
                    "read": v["blocks_read"],
                    "top (block, combinations, series per combination, seconds c/s/t, max rss MB)": [
                        [
                            r["block"],
                            r["combinations"],
                            r.get("series_per_combination"),
                            r.get("seconds (combinations, series projection, three tables)"),
                            r.get("max_rss_mb"),
                        ]
                        for r in v["top"]
                    ],
                    "errors": v["errors"],
                }
                for s, v in big.items()
            },
        )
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
        for r in big["eurostat"]["top"]:  # the large datasets weigh the bytes per combination
            if r.get("combinations") and "bytes (series held, series new, breakdown tables)" in r:
                bt["combinations"] += r["combinations"]
                bt["breakdown"] += r["bytes (series held, series new, breakdown tables)"][2]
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
        note("p4 9 cleanup", {"cleanup": cleanup(cat, client), "minutes": minutes()})
        shutil.rmtree(TMP, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
