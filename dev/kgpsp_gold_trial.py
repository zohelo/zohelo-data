"""Dev trial (scratch only): per-block Gold of the KG PSP standard summary tables (#3508).

Runs warehouse/observations.py for kgpsp_interventions into the scratch namespace and prefix zz_dev_kgpspgold: the
first-load guard, the load, a second run with nothing to do, then checks of the scratch tables against production
Silver (expected rows = Silver rows with value_status ok, per year, table and level; value sums), the grain
(series_key x date_key), null keys, unmatched geography codes, units against the unit_map seed rows, spot values for
Poland and Warsaw, and every row of the curated gold.build_kgpsp_interventions for 2016-2022 (published, not summed)
found in the new tables with the same value. The gmina rows of the source's geography macro (new in this PR) are not
in production gold.map_geography yet, so the trial adds them to the exported geo_map lookup by the macro's rule, from
production gold.dim_geography. Reads production Silver, gold.map_geography, gold.dim_geography and the curated build
table; writes nothing outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.kgpsp_gold_trial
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

NS = "zz_dev_kgpspgold"
SOURCE = "kgpsp_interventions"
TABLE = "kgpsp_interventions_counts"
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


def gmina_rows(cat) -> pa.Table:
    """The macro's new gmina rows (TERC without the type digit, types 1, 2, 3, 8, 9) from production dim_geography."""
    geo = (
        cat.load_table(("gold", "dim_geography"))
        .scan(row_filter="level_name == 'gmina'", selected_fields=("terc_code", "geography_key", "level_name"))
        .to_arrow()
    )
    con = duckdb.connect()
    con.register("geo", geo)
    out = con.sql(
        "select substr(terc_code, 1, 6) as source_code, geography_key from geo "
        "where level_name = 'gmina' and length(terc_code) = 7 and substr(terc_code, 7, 1) in ('1','2','3','8','9')"
    ).to_arrow_table()
    con.close()
    return out


_original_export = obs.export_lookups


def export_with_gminas(cat, source, directory):
    paths, geo_map = _original_export(cat, source, directory)
    rows = gmina_rows(cat)
    codes, keys = rows.column("source_code").to_pylist(), rows.column("geography_key").to_pylist()
    new = {c: k for c, k in zip(codes, keys, strict=True) if c not in geo_map}
    ADDED.update({"gmina_rows": len(codes), "distinct_codes": len(set(codes)), "added": len(new)})
    geo_map = {**geo_map, **new}
    table = pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())})
    pq.write_table(table, paths["geo_map"])
    return paths, geo_map


obs.export_lookups = export_with_gminas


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
        _, geo_map = export_with_gminas(cat, SOURCE, __import__("pathlib").Path(d))
    con.register("geo_map", pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}))
    return {"silver": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)], "geo_map": dict(ADDED)}


def stage_profile(con) -> dict:
    with open("warehouse/entity/gold_kgpsp_interventions_build.sql", encoding="utf-8") as fh:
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
        "silver_profile": con.execute(
            "select report_year, table_code, area_level, count(*), count(*) filter (where value_status <> 'ok'), "
            "count(distinct area_code) from silver group by all order by all"
        ).fetchall(),
        "not_numeric_texts": con.execute(
            "select value_text, count(*) from silver where value_status <> 'ok' group by 1 order by 2 desc limit 5"
        ).fetchall(),
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, "
        "split_part(o.measure_key, ':', 3) as unit_code, "
        "substr(split_part(o.measure_key, '@', 1), length('kgpsp_interventions:kgpsp_interventions_counts:') + 1) "
        "as unit_measure from o join s using (series_key)"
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
            "with e as (select make_date(report_year, 1, 1) as date_key, "
            "case table_code when '1' then 'incidents' else 'persons' end || ':' || measure_code as unit_measure, "
            "count(*) filter (where value_status = 'ok') as expected, sum(value) filter (where value_status = 'ok') "
            "as silver_sum from silver group by all), "
            "a as (select date_key, unit_measure, count(*) as gold_rows, sum(value) as gold_sum from og group by all) "
            "select e.date_key::varchar, unit_measure, expected, gold_rows, silver_sum, gold_sum "
            "from e full join a using (date_key, unit_measure) "
            "where expected is distinct from gold_rows or silver_sum is distinct from gold_sum order by 1, 2 limit 10"
        ).fetchall(),
        "silver_gold_totals": one(
            con,
            "select (select count(*) from silver), (select count(*) filter (where value_status = 'ok') from silver), "
            "(select count(*) from o)",
        ),
        "units_without_unit_map": sorted(units - unit_map),
        "gmina_rows_by_year": con.execute(
            "select year(date_key), count(*), count(distinct geography_source_code), "
            "count(*) filter (where geography_key = '_X') from og where length(geography_source_code) <> 2 "
            "group by 1 order by 1"
        ).fetchall(),
    }


def spot(con) -> dict:
    return {
        "poland_all_incidents": con.execute(
            "select year(date_key), value from og where geography_key = 'PL' "
            "and unit_measure = 'incidents:OGÓŁEM' order by 1"
        ).fetchall(),
        "gmina_sum_all_incidents_2023_2025": con.execute(
            "select year(date_key), sum(value), count(*) from og where length(geography_source_code) <> 2 "
            "and unit_measure = 'incidents:OGÓŁEM' group by 1 order by 1"
        ).fetchall(),
        "warszawa_rows_all_incidents": con.execute(
            "select year(date_key), count(*), sum(value), "
            "sum(value) filter (where geography_source_code like 'city_row:%') from og "
            "where (geography_source_code like '1465%' or geography_source_code = 'city_row:146501') "
            "and unit_measure = 'incidents:OGÓŁEM' group by 1 order by 1"
        ).fetchall(),
        "city_rows": con.execute(
            "select geography_source_code, year(date_key), value from og where geography_source_code like 'city_row:%' "
            "and unit_measure = 'incidents:OGÓŁEM' order by 1, 2"
        ).fetchall(),
    }


def curated(con, cat) -> list:
    arrow = (
        cat.load_table(("gold", "build_kgpsp_interventions"))
        .scan(selected_fields=("measure_key", "geography_source_code", "geography_key", "date_key", "value"))
        .to_arrow()
    )
    con.register("cur", arrow)
    con.execute(
        """create or replace temp table cur_found as
           select c.*, n.value as new_value, n.value is not null and n.value = c.value as found
           from cur as c
           left join og as n
             on n.measure_key = 'kgpsp_interventions:kgpsp_interventions_counts:'
                || split_part(c.measure_key, ':', 3) || ':'
                || substr(c.measure_key, length(split_part(c.measure_key, ':', 1) || split_part(c.measure_key, ':', 2)
                   || split_part(c.measure_key, ':', 3)) + 4) || '@A'
            and n.geography_source_code = c.geography_source_code and n.geography_key = c.geography_key
            and n.date_key = c.date_key"""
    )
    return [
        con.execute(
            "select year(date_key) < 2023 as published, count(*), count(*) filter (where found), "
            "count(*) filter (where new_value is null) from cur_found group by 1 order by 1"
        ).fetchall(),
        con.execute(
            "select measure_key, geography_source_code, date_key::varchar, value, new_value from cur_found "
            "where not found and year(date_key) < 2023 limit 5"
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
        annotate("notice", "kgpsp gold trial: stage on silver", pre)
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "kgpsp gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        core = {**views(con, cat), **common(con)}
        detail = {k: core.pop(k) for k in ("geo_unmatched", "geo_matched", "units")}
        annotate("notice", "kgpsp gold trial: gold", core)
        annotate("notice", "kgpsp gold trial: geography and units", detail)
        annotate("notice", "kgpsp gold trial: checks", checks(con))
        sp = spot(con)
        sp["curated_found"] = curated(con, cat)
        annotate("notice", "kgpsp gold trial: curated and Poland", sp)
        con.close()
    except Exception:
        annotate("error", "kgpsp gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "kgpsp gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
