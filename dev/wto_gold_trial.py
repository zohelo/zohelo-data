"""Dev trial (scratch only): per-block Gold of WTO Stats, OECD-WTO BaTIS BPM6 (#3512).

Runs warehouse/observations.py for wto_stats into the scratch namespace and prefix zz_dev_wtogold: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver
(expected rows = non-null values per value kind, flow and item; value sums), the grain (series_key x date_key), null
keys, unmatched geography codes, units against the unit_map seed rows, status counts, spot values for Poland, and
every row of the curated gold.build_wto_stats found in the new tables with the same value. The World row (WL ->
WB:WLD) of the source's geography macro (new in this PR) is not in production gold.map_geography yet, so the trial
adds it to the exported geo_map lookup. Reads production Silver, gold.map_geography and the curated build table;
writes nothing outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.wto_gold_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import os
import subprocess
import tempfile
import time
import traceback

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_wtogold"
SOURCE = "wto_stats"
TABLE = "wto_stats_services_trade"
PREFIX = "wto_stats:wto_stats_services_trade:USD_MN:"
ADDED: dict = {}


def connect():
    con = duckdb.connect()
    con.execute("SET memory_limit = '8GB'; SET preserve_insertion_order = false")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "])"


_original_export = obs.export_lookups


def export_with_world(cat, source, directory):
    paths, geo_map = _original_export(cat, source, directory)
    ADDED.update({"geo_map_rows": len(geo_map), "WL_before": geo_map.get("WL")})
    geo_map = {**geo_map, "WL": "WB:WLD"}
    table = pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())})
    pq.write_table(table, paths["geo_map"])
    return paths, geo_map


obs.export_lookups = export_with_world


def run(*extra: str) -> list:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", NS, "--minutes", "60", *extra])
    brief = [out["result"], out.get("built", 0), out.get("rows", 0), out.get("rejected", 0), out.get("failed", 0)]
    if out.get("rejected_blocks") or out.get("failed_blocks"):
        brief.append({"rejected": out.get("rejected_blocks"), "failed": out.get("failed_blocks")})
    if "coverage" in out:
        c = out["coverage"]
        brief.append([c["blocks_in_gold"], c["blocks_in_silver"], c["series_in_gold"], c["coverage_pct"]])
    brief.append(round(time.monotonic() - started))
    return brief


def cleanup(cat, client) -> dict:
    gone = {"tables": 0, "objects": 0}
    names = [f"{SOURCE}_{t}" for t in obs.TABLES] + [obs.REJECTED[1]]
    errors = []
    for _ in range(3):
        listed = [t[1] for t in cat.list_tables(NS)] if (NS,) in cat.list_namespaces() else []
        if not listed:
            break
        for name in listed:
            try:
                cat.drop_table((NS, name))
                gone["tables"] += 1
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}")
        time.sleep(5)
    with contextlib.suppress(Exception):
        cat.drop_namespace(NS)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    left = sum(
        len(p.get("Contents", []))
        for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/")
    )
    production = {t[1] for t in cat.list_tables("gold")}
    return {
        **gone,
        "objects_left": left,
        "namespace_left": (NS,) in cat.list_namespaces(),
        "drop_errors": errors[:5],
        "production_gold_tables_of_this_load": sorted(production & set(names) - {obs.REJECTED[1]}),
    }


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


def silver_view(con, cat) -> dict:
    silver = obs.silver_blocks(cat, SOURCE)
    item = silver[TABLE]
    con.execute(f"create or replace view silver as select * from {files(item['paths'])}")
    with tempfile.TemporaryDirectory() as d:
        _, geo_map = export_with_world(cat, SOURCE, __import__("pathlib").Path(d))
    con.register("geo_map", pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}))
    return {"silver": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)], "geo_map": dict(ADDED)}


def stage_profile(con) -> dict:
    with open("warehouse/entity/gold_wto_stats_build.sql", encoding="utf-8") as fh:
        sql = fh.read()
    con.execute(f"create or replace temp table st as {sql}")
    con.execute(
        "create or replace temp view stk as select *, measure_key || '|' || geography_key || "
        "case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end || '|' || "
        "breakdown_json as series_key from st"
    )
    return {
        "stage_rows": one(con, "select count(*) from st")[0],
        "stage_dup_keys": one(
            con, "select count(*) from (select 1 from stk group by series_key, date_key having count(*) > 1)"
        )[0],
        "stage_dup_sample": con.execute(
            "select series_key, date_key::varchar, count(*) from stk group by 1, 2 having count(*) > 1 limit 3"
        ).fetchall(),
        "silver_profile": one(
            con,
            "select count(*), count(reported_value), count(final_value), count(balanced_value), min(year), "
            "max(year), any_value(release), count(distinct release), count(*) filter (where year is null) from silver",
        ),
        "silver_reporters": con.execute(
            "select reporter_type, reporter_code = 'PL', partner_code = 'PL', count(*), count(distinct reporter_code) "
            "from silver group by all order by all"
        ).fetchall(),
        "group_reporters": con.execute(
            "select reporter_code, any_value(reporter_name), count(*) from silver where reporter_type = 'g' "
            "group by 1 order by 1"
        ).fetchall(),
        "zero_values": one(
            con,
            "select count(*) filter (where reported_value = 0), count(*) filter (where final_value = 0), "
            "count(*) filter (where balanced_value = 0), count(*) filter (where final_value < 0) from silver",
        ),
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, s.breakdown_json, "
        "json_extract_string(s.breakdown_json, '$.partner') as partner, "
        "split_part(o.measure_key, ':', 3) as unit_code, "
        f"substr(split_part(o.measure_key, '@', 1), length('{PREFIX}') + 1) "
        "as codes from o join s using (series_key)"
    )
    return {"gold_mb": {n: round(sum(h["bytes"] for h in s.values()) / 1e6, 2) for n, s in state.items()}}


def common(con) -> dict:
    rows, dup = one(
        con,
        "select coalesce(sum(n), 0), count(*) filter (where n > 1) "
        "from (select count(*) as n from o group by series_key, date_key)",
    )
    return {
        "rows": rows,
        "dup_series_x_date": dup,
        "null_keys": one(
            con,
            "select count(*) from o where series_key is null or measure_key is null or geography_key is null "
            "or date_key is null or frequency is null or value is null or observation_status_key is null",
        )[0],
        "series_measures": one(con, "select (select count(*) from s), (select count(*) from m)"),
        "freq": con.execute(
            "select frequency, count(*), min(date_key)::varchar, max(date_key)::varchar from o group by 1"
        ).fetchall(),
        "zero_neg_nan": one(
            con,
            "select count(*) filter (where value = 0), count(*) filter (where value < 0), "
            "count(*) filter (where isnan(value) or isinf(value)) from o",
        ),
        "geo_unmatched": con.execute(
            "select geography_source_code, sum(points) from g where geography_key = '_X' group by 1 order by 1 limit 20"
        ).fetchall(),
        "geo_unmatched_codes": one(
            con, "select count(distinct geography_source_code) from g where geography_key = '_X'"
        )[0],
        "geo_matched": con.execute(
            "select length(geography_source_code), count(distinct geography_source_code), sum(points) from g "
            "where geography_key <> '_X' group by 1 order by 1"
        ).fetchall(),
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 1").fetchall(),
        "measure_name_null": one(
            con, "select count(*) filter (where measure_name is null or unit_name is null) from m"
        )[0],
    }


def checks(con) -> dict:
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct unit_key from m").fetchall()}
    return {
        "silver_vs_gold_mismatch": con.execute(
            "with k as (select * from (values ('reported'), ('final'), ('balanced')) as t (kind)), "
            "e as (select flow || '.' || item_code || '.' || kind as codes, make_date(year, 1, 1) as date_key, "
            "count(case kind when 'reported' then reported_value when 'final' then final_value "
            "else balanced_value end) as expected, "
            "sum(case kind when 'reported' then reported_value when 'final' then final_value "
            "else balanced_value end) as silver_sum from silver cross join k group by all), "
            "a as (select codes, date_key, count(*) as gold_rows, sum(value) as gold_sum from og group by all) "
            "select codes, e.date_key::varchar, expected, gold_rows, silver_sum, gold_sum "
            "from e full join a using (codes, date_key) where coalesce(expected, 0) <> coalesce(gold_rows, 0) "
            "or abs(coalesce(silver_sum, 0) - coalesce(gold_sum, 0)) > 1e-6 order by 1, 2 limit 10"
        ).fetchall(),
        "silver_gold_totals": one(
            con,
            "select (select count(*) from silver), "
            "(select count(reported_value) + count(final_value) + count(balanced_value) from silver), "
            "(select count(*) from o)",
        ),
        "units_without_unit_map": sorted(units - unit_map),
        "status_by_kind": con.execute(
            "select split_part(codes, '.', 3), observation_status_key, count(*) from og group by all order by all"
        ).fetchall(),
        "total_series": one(con, "select count(*) filter (where is_total), count(*) from s"),
    }


def spot(con) -> dict:
    return {
        "poland_exports_S_world": con.execute(
            "select year(date_key), split_part(codes, '.', 3), value, observation_status_key from og "
            "where geography_key = 'PL' and codes like 'X.S.%' and partner = 'WL' "
            "and year(date_key) >= 2022 order by 1, 2"
        ).fetchall(),
        "germany_imports_S_from_poland_2024": con.execute(
            "select split_part(codes, '.', 3), value from og where geography_key = 'DE' and codes like 'M.S.%' "
            "and partner = 'PL' and year(date_key) = 2024 order by 1"
        ).fetchall(),
        "world_reporter_X_S_from_PL": con.execute(
            "select geography_source_code, geography_key, year(date_key), split_part(codes, '.', 3), value from og "
            "where geography_source_code in ('WL', 'EU') and codes like 'X.S.%' and year(date_key) = 2024 "
            "and partner = 'PL' order by 1, 4"
        ).fetchall(),
    }


def curated(con, cat) -> list:
    arrow = (
        cat.load_table(("gold", "build_wto_stats"))
        .scan(selected_fields=("measure_key", "geography_key", "breakdown_json", "date_key", "value",
                               "observation_status_key"))
        .to_arrow()
    )
    con.register("cur", arrow)
    con.execute(
        f"""create or replace temp table cur_found as
           select c.*, n.value as new_value, n.observation_status_key as new_status,
                  n.value is not null and n.value = c.value as found
           from cur as c
           left join og as n
             on n.measure_key = '{PREFIX}' || split_part(c.measure_key, ':', 4) || '@A'
            and n.geography_key = c.geography_key and n.date_key = c.date_key
            and n.breakdown_json = c.breakdown_json"""
    )
    return [
        one(
            con,
            "select count(*), count(*) filter (where found), count(*) filter (where new_value is null), "
            "count(*) filter (where found and new_status <> observation_status_key) from cur_found",
        ),
        con.execute(
            "select measure_key, breakdown_json, date_key::varchar, value, new_value from cur_found "
            "where not found limit 5"
        ).fetchall(),
    ]


def main() -> None:
    tmp = "/mnt/duckdb_tmp"
    try:
        subprocess.run(["sudo", "mkdir", "-p", tmp], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=True)
    except Exception:
        tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = catalog(), s3()
    before = cleanup(cat, client)
    obs.annotate = lambda *a, **k: None
    try:
        con = connect()
        pre = {"cleanup_before": before, **silver_view(con, cat), **stage_profile(con)}
        annotate("notice", "wto gold trial: stage on silver", pre)
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "wto gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        core = {**views(con, cat), **common(con)}
        detail = {k: core.pop(k) for k in ("geo_unmatched", "geo_matched", "units")}
        annotate("notice", "wto gold trial: gold", core)
        annotate("notice", "wto gold trial: geography and units", detail)
        annotate("notice", "wto gold trial: checks", checks(con))
        sp = spot(con)
        sp["curated_found"] = curated(con, cat)
        annotate("notice", "wto gold trial: curated and Poland", sp)
        con.close()
    except Exception:
        annotate("error", "wto gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "wto gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
