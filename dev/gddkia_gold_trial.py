"""Dev trial (scratch only): per-block Gold of GDDKiA's traffic census GPR (#3515).

Production has Bronze (Pipeline run 46623640415, 1 Dec) but no silver.gddkia_gpr_sdrr yet (the weekly platform build
of Sunday makes it), so the trial first builds main's Silver model from production Bronze into zz_dev_gprsilver (with
the model's yml tests) and points the builder at it. Then it runs warehouse/observations.py for gddkia_gpr into the
scratch namespace and prefix zz_dev_gpr: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver
(expected rows = measured SDRR cells plus one length per section; counts and sums per road class x measure x
edition), the grain (series_key x date_key), null keys, unmatched geography codes, units against the unit_map seed
rows, how sections link across the two editions, spot values, and the curated network means (main's
poc_build_gddkia_gpr on the same Silver) recomputed from the new rows. Reads production Bronze and
gold.map_geography; writes nothing outside the two scratch namespaces, which it removes. At most 10 annotations.
Deleted before merge.

python -m dev.gddkia_gold_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import traceback

import duckdb
import jinja2
import pyarrow as pa
import yaml

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_gpr"
SOURCE = "gddkia_gpr"
TABLE = "gddkia_gpr_sdrr"
PREFIX = "gddkia_gpr:gddkia_gpr_sdrr:"
SILVER_NS = "zz_dev_gprsilver"
ROOT = Path(__file__).resolve().parents[1]
CURATED: list = []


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


def render(path: Path, tables: dict[str, str]) -> str:
    macros = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text()
    text = macros + re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def yml_tests(con) -> dict[str, int]:
    failures = {}
    path = ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml"
    for model in yaml.safe_load(path.read_text())["models"]:
        for test in model.get("tests", []):
            if "unique" in test:
                expr = test["unique"]["column_name"]
                failures["unique"] = one(
                    con, f"select count(*) from (select 1 from b_silver group by {expr} having count(*) > 1)"
                )[0]
        for column in model.get("columns", []):
            c = column["name"]
            for test in column.get("tests", []):
                if test == "not_null":
                    failures[f"not_null {c}"] = one(con, f"select count(*) from b_silver where {c} is null")[0]
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"accepted {c}"] = one(
                        con,
                        f"select count(*) from b_silver where {c} is not null and cast({c} as varchar) not in "
                        "(select v from allowed)",
                    )[0]
    return {k: v for k, v in failures.items() if v} or {"all": 0}


def drop_silver(cat, client) -> list:
    dropped = 0
    if (SILVER_NS,) in cat.list_namespaces():
        for t in cat.list_tables(SILVER_NS):
            with contextlib.suppress(Exception):
                cat.drop_table(t)
                dropped += 1
        with contextlib.suppress(Exception):
            cat.drop_namespace(SILVER_NS)
    bucket, objects = req("STORAGE_LAKEHOUSE_BUCKET_NAME"), 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=SILVER_NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            objects += len(keys)
    return [dropped, objects, (SILVER_NS,) in cat.list_namespaces()]


def build_silver(cat) -> dict:
    """silver.gddkia_gpr_sdrr of main, built from production Bronze into SILVER_NS; the builder reads it."""
    started = time.monotonic()
    con = duckdb.connect()
    with contextlib.suppress(Exception):
        con.execute("SET produce_arrow_string_view = false")
    bronze = cat.load_table(("bronze", "gddkia_gpr_cells")).scan().to_arrow()
    con.register("b", bronze)
    sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{TABLE}.sql", {"gddkia_gpr_cells": "b"})
    con.execute("create table b_silver as " + sql)
    tests = yml_tests(con)
    with tempfile.TemporaryDirectory() as d:
        _, geo_map = obs.export_lookups(cat, SOURCE, Path(d))
    con.register(
        "gm",
        pa.table(
            {
                "source_system": [SOURCE] * len(geo_map),
                "source_code": list(geo_map),
                "geography_key": list(geo_map.values()),
            }
        ),
    )
    cur_sql = render(
        ROOT / "warehouse/models/gold/poc_build_gddkia_gpr.sql", {TABLE: "b_silver", "poc_map_geography": "gm"}
    )
    cur = con.sql(f"select measure_key, geography_key, date_key, value from ({cur_sql})").arrow()
    CURATED.append(cur.read_all() if hasattr(cur, "read_all") else cur)
    arrow = con.sql("select * from b_silver").arrow()
    arrow = arrow.read_all() if hasattr(arrow, "read_all") else arrow  # duckdb 2.0 returns a reader
    if (SILVER_NS,) not in cat.list_namespaces():
        cat.create_namespace(SILVER_NS)
    table = cat.create_table((SILVER_NS, TABLE), schema=arrow.schema)
    table.append(arrow)
    obs.SOURCES[SOURCE]["tables"] = {TABLE: ((SILVER_NS, TABLE), obs.SOURCES[SOURCE]["tables"][TABLE][1])}
    out = {
        "bronze_rows": bronze.num_rows,
        "bronze_versions": con.sql(
            "select string_agg(distinct entity || '=' || source_version, ' ' order by entity || '=' || source_version) "
            "from b"
        ).fetchall()[0][0],
        "silver_rows": arrow.num_rows,
        "silver_yml_test_failures": tests,
        "curated_rows": CURATED[0].num_rows,
        "seconds": round(time.monotonic() - started),
    }
    con.close()
    return out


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
    gone = {"tables": 0, "objects": 0, "silver": drop_silver(cat, client)}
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
        _, geo_map = obs.export_lookups(cat, SOURCE, Path(d))
    con.register("geo_map", pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}))
    return {"silver": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)], "geo_map_rows": len(geo_map)}


def stage_profile(con) -> dict:
    with open("warehouse/entity/gold_gddkia_gpr_build.sql", encoding="utf-8") as fh:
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
        "silver_by_status": con.execute(
            "select edition_code, road_class, value_status, count(*), count(value), "
            "count(distinct section_code) from silver group by all order by all"
        ).fetchall(),
        "silver_sections": one(
            con,
            "select count(*) filter (where vehicle_class = 'motor_vehicles'), "
            "count(distinct edition_code || road_class || section_code), "
            "count(*) filter (where road_number is null), count(*) filter (where section_name is null), "
            "count(*) filter (where vehicle_class = 'motor_vehicles' and length_km = 0), "
            "count(*) filter (where vehicle_class = 'motor_vehicles' and length_km is null), "
            "count(*) filter (where value = 0), count(*) filter (where from_erratum), "
            "count(distinct voivodeship_code) from silver",
        ),
        "length_repeated_consistently": one(
            con,
            "select count(*) from (select edition_code, road_class, section_code from silver group by all "
            "having count(distinct length_km) > 1 or count(distinct road_number) > 1 "
            "or count(distinct voivodeship_code) > 1)",
        )[0],
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, s.breakdown_json, "
        "json_extract_string(s.breakdown_json, '$.section') as section_code, "
        "json_extract_string(s.breakdown_json, '$.road') as road_number, "
        "split_part(o.measure_key, ':', 3) as unit_code, "
        "split_part(split_part(split_part(o.measure_key, '@', 1), ':', 4), '.', 1) as road_class, "
        "split_part(split_part(split_part(o.measure_key, '@', 1), ':', 4), '.', 2) as measure_code "
        "from o join s using (series_key)"
    )
    return {"gold_mb": {n: round(sum(h["bytes"] for h in s.values()) / 1e6, 3) for n, s in state.items()}}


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
            "select frequency, date_key::varchar, period_label, count(*) from o group by all order by all"
        ).fetchall(),
        "zero_neg_nan": one(
            con,
            "select count(*) filter (where value = 0), count(*) filter (where value < 0), "
            "count(*) filter (where isnan(value) or isinf(value)) from o",
        ),
        "status": con.execute("select observation_status_key, count(*) from o group by 1").fetchall(),
        "geo_unmatched": con.execute(
            "select geography_source_code, sum(points) from g where geography_key = '_X' group by 1 order by 1 limit 20"
        ).fetchall(),
        "geo_matched": one(
            con,
            "select count(distinct geography_source_code), count(distinct geography_key), sum(points) from g "
            "where geography_key <> '_X'",
        ),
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
            "with e as (select road_class, vehicle_class as measure_code, make_date(edition_year, 1, 1) as date_key, "
            "count(*) as expected, sum(value) as silver_sum from silver where value_status = 'ok' group by all "
            "union all select road_class, 'length_km', make_date(edition_year, 1, 1), count(length_km), "
            "sum(length_km) from silver where vehicle_class = 'motor_vehicles' group by all), "
            "a as (select road_class, measure_code, date_key, count(*) as gold_rows, sum(value) as gold_sum "
            "from og group by all) "
            "select road_class, measure_code, e.date_key::varchar, expected, gold_rows, silver_sum, gold_sum "
            "from e full join a using (road_class, measure_code, date_key) "
            "where coalesce(expected, 0) <> coalesce(gold_rows, 0) "
            "or abs(coalesce(silver_sum, 0) - coalesce(gold_sum, 0)) > 1e-6 order by 1, 2, 3 limit 10"
        ).fetchall(),
        "silver_gold_totals": one(
            con,
            "select (select count(*) from silver), "
            "(select count(*) filter (where value_status = 'ok') "
            "+ count(length_km) filter (where vehicle_class = 'motor_vehicles') from silver), "
            "(select count(*) from o)",
        ),
        "not_measured_in_gold": one(
            con,
            "select count(*) from silver as v join og on og.road_class = v.road_class "
            "and og.measure_code = v.vehicle_class and og.section_code = v.section_code "
            "and og.date_key = make_date(v.edition_year, 1, 1) where v.value_status <> 'ok'",
        )[0],
        "units_without_unit_map": sorted(units - unit_map),
        "rows_by_measure": con.execute(
            "select road_class, measure_code, unit_code, count(*) from og group by all order by all"
        ).fetchall(),
    }


def editions(con) -> dict:
    """How a section key (road class x road x section) links the two editions."""
    return {
        "sections_per_edition_and_shared": con.execute(
            "with k as (select distinct road_class, section_code, road_number, year(date_key) as y from og "
            "where measure_code = 'length_km'), "
            "sh as (select a.road_class, count(*) as n from k a join k b using (road_class, section_code, road_number) "
            "where a.y = 2020 and b.y = 2025 group by 1) "
            "select k.road_class, count(*) filter (where y = 2020), count(*) filter (where y = 2025), any_value(sh.n) "
            "from k left join sh using (road_class) group by 1 order by 1"
        ).fetchall(),
        "same_section_number_other_road": one(
            con,
            "with k as (select distinct road_class, section_code, road_number, year(date_key) as y from og "
            "where measure_code = 'length_km') select count(*) from k a join k b using (road_class, section_code) "
            "where a.y = 2020 and b.y = 2025 and a.road_number is distinct from b.road_number",
        )[0],
        "shared_key_same_name": one(
            con,
            "with k as (select distinct edition_year, road_class, section_code, road_number, section_name "
            "from silver) select count(*), count(*) filter (where a.section_name = b.section_name) "
            "from k a join k b using (road_class, section_code, road_number) "
            "where a.edition_year = 2020 and b.edition_year = 2025",
        ),
    }


def spot(con) -> dict:
    return {
        "largest_dk_motor_vehicles_2025": con.execute(
            "select geography_key, road_number, section_code, value from og where road_class = 'dk' "
            "and measure_code = 'motor_vehicles' and year(date_key) = 2025 order by value desc limit 3"
        ).fetchall(),
        "silver_same_cells": con.execute(
            "select voivodeship_code, road_number, section_code, section_name, value, length_km from silver "
            "where road_class = 'dk' and vehicle_class = 'motor_vehicles' and edition_year = 2025 "
            "order by value desc nulls last limit 3"
        ).fetchall(),
    }


def curated(con, cat) -> list:
    """The curated length-weighted means of motor vehicles, recomputed from the new rows."""
    con.register("cur", CURATED[0])
    con.execute(
        """create or replace temp table cur_cmp as
           with sec as (
               select a.road_class, a.date_key, a.geography_key, a.section_code, a.road_number,
                      a.value as mv, b.value as len
               from og as a join og as b
                 on a.road_class = b.road_class and a.date_key = b.date_key and a.section_code = b.section_code
                and a.road_number is not distinct from b.road_number and b.measure_code = 'length_km'
               where a.measure_code = 'motor_vehicles' and b.value > 0),
           mean as (
               select road_class, date_key, area, round(sum(mv * len) / sum(len)) as value, count(*) as n
               from (select *, geography_key as area from sec union all select *, 'PL' from sec)
               group by all)
           select c.measure_key, c.geography_key, c.date_key, c.value, m.value as recomputed, m.n
           from cur as c left join mean as m
             on split_part(c.measure_key, ':', 4) = m.road_class and c.date_key = m.date_key
            and c.geography_key = m.area
           where split_part(c.measure_key, ':', 5) = 'motor_vehicles'"""
    )
    return [
        one(
            con,
            "select count(*), count(*) filter (where recomputed = value), count(*) filter (where recomputed is null) "
            "from cur_cmp",
        ),
        con.execute(
            "select measure_key, geography_key, date_key::varchar, value, recomputed from cur_cmp "
            "where recomputed is distinct from value limit 5"
        ).fetchall(),
        con.execute(
            "select measure_key, date_key::varchar, value, n from cur_cmp where geography_key = 'PL' order by 1, 2"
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
        pre = {"cleanup_before": before, "built_silver": build_silver(cat)}
        pre.update({**silver_view(con, cat), **stage_profile(con)})
        annotate("notice", "gpr gold trial: stage on silver", pre)
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "gpr gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        core = {**views(con, cat), **common(con)}
        detail = {k: core.pop(k) for k in ("geo_unmatched", "geo_matched", "units", "freq")}
        annotate("notice", "gpr gold trial: gold", core)
        annotate("notice", "gpr gold trial: geography, units, periods", detail)
        annotate("notice", "gpr gold trial: checks", checks(con))
        annotate("notice", "gpr gold trial: editions", editions(con))
        sp = spot(con)
        sp["curated_recomputed"] = curated(con, cat)
        annotate("notice", "gpr gold trial: curated and spot values", sp)
        con.close()
    except Exception:
        annotate("error", "gpr gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "gpr gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
