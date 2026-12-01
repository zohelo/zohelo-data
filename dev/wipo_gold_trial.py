"""Dev trial (scratch only): per-block Gold of WIPO IP Statistics (#3493).

Runs warehouse/observations.py for wipo_ip_stats into the scratch namespace and prefix zz_dev_wipogold: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver
(expected rows = Silver rows with a count and a year, per table and measure), the grain (series_key x date_key), null
keys, unmatched geography codes, units against the unit_map seed rows, Poland's values, and every row of the curated
gold.build_wipo_ip_stats (sums by office and by origin per class, and the patent field totals) recomputed from the new
tables by source code. Reads production Silver, gold.map_geography and the curated build table; writes nothing
outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.wipo_gold_trial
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

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_wipogold"
SOURCE = "wipo_ip_stats"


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


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    silver = obs.silver_blocks(cat, SOURCE)
    out = {}
    for block, item in silver.items():
        short = block.removeprefix("wipo_ip_stats_")
        con.execute(f"create or replace view sv_{short} as select * from {files(item['paths'])}")
        out[block] = [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 1)]
    con.execute(
        "create or replace view sv as "
        "select 'wipo_ip_stats_patent_publications' as block_id, measure, office_code, origin_code, "
        "technology_field_code as class_code, 'technology_field' as dim, year, value from sv_patent_publications "
        "union all select 'wipo_ip_stats_patent_grants', measure, office_code, origin_code, technology_field_code, "
        "'technology_field', year, value from sv_patent_grants "
        "union all select 'wipo_ip_stats_designs', measure, office_code, origin_code, locarno_class, "
        "'locarno_class', year, value from sv_designs"
    )
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, "
        "json_extract_string(s.breakdown_json, '$.applicant_origin') as origin_code, "
        "coalesce(json_extract_string(s.breakdown_json, '$.technology_field'), "
        "json_extract_string(s.breakdown_json, '$.locarno_class')) as class_code, "
        "split_part(split_part(o.measure_key, '@', 1), ':', 4) as design_measure "
        "from o join s using (series_key)"
    )
    return {
        "silver": out,
        "gold_mb": {n: round(sum(h["bytes"] for h in s.values()) / 1e6, 2) for n, s in state.items()},
    }


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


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
        "rows_by_block": con.execute("select block_id, count(*) from o group by 1 order by 1").fetchall(),
        "freq": con.execute(
            "select frequency, count(*), min(date_key)::varchar, max(date_key)::varchar from o group by 1 order by 1"
        ).fetchall(),
        "status": con.execute("select observation_status_key, count(*) from o group by 1 order by 2 desc").fetchall(),
        "zero_nan_inf": one(
            con,
            "select count(*) filter (where value <= 0), count(*) filter (where isnan(value)), "
            "count(*) filter (where isinf(value)) from o",
        ),
        "geo_unmatched": con.execute(
            "select geography_source_code, sum(points) from g where geography_key = '_X' group by 1 order by 2 desc"
        ).fetchall(),
        "geo_matched_codes": one(con, "select count(distinct geography_source_code) from g where geography_key <> '_X'")[0],
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 3 desc").fetchall(),
        "measures": con.execute(
            "select measure_key, series, points, areas, points_geography_unmatched, points_total_series from m order by 1"
        ).fetchall(),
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
        "silver_vs_gold_by_measure": con.execute(
            "with e as (select block_id, measure, count(*) as silver_rows, "
            "count(*) filter (where value is not null and year is not null) as expected, "
            "count(*) filter (where value <= 0) as silver_zero, sum(value) as silver_sum from sv group by 1, 2), "
            "a as (select block_id, case when block_id = 'wipo_ip_stats_designs' then design_measure "
            "else case when block_id like '%publications' then 'publications' else 'grants' end end as measure, "
            "count(*) as gold_rows, sum(value) as gold_sum from og group by 1, 2) "
            "select e.block_id, e.measure, silver_rows, expected, gold_rows, silver_zero, silver_sum = gold_sum "
            "from e left join a using (block_id, measure) order by 1, 2"
        ).fetchall(),
        "silver_versions": con.execute(
            "select 'pub', min(year), max(year), count(distinct source_version), any_value(source_version) "
            "from sv_patent_publications union all select 'des', min(year), max(year), "
            "count(distinct source_version), any_value(source_version) from sv_designs"
        ).fetchall(),
        "is_total": one(con, "select count(*) filter (where is_total), count(*) filter (where not is_total) from s"),
        "units_without_unit_map": sorted(units - unit_map),
        "poland_office": con.execute(
            "select measure_key, period_label, count(*), sum(value) from og where geography_key = 'PL' "
            "and date_key = date '2022-01-01' group by 1, 2 order by 1"
        ).fetchall(),
        "poland_origin_grants_2022_top_offices": con.execute(
            "select geography_source_code, sum(value) from og where origin_code = 'PL' "
            "and block_id = 'wipo_ip_stats_patent_grants' and date_key = date '2022-01-01' "
            "group by 1 order by 2 desc limit 5"
        ).fetchall(),
        "poland_rows_series": one(
            con,
            "select (select count(*) from og where geography_key = 'PL'), "
            "(select count(*) from og where origin_code = 'PL'), "
            "(select count(distinct series_key) from og where geography_key = 'PL' or origin_code = 'PL')",
        ),
    }


def curated(con, cat) -> list:
    """Every row of the curated build_wipo_ip_stats recomputed from the new rows by source code, class and year."""
    arrow = (
        cat.load_table(("gold", "build_wipo_ip_stats"))
        .scan(selected_fields=("block_id", "measure_codes", "geography_source_code", "breakdown_json", "date_key", "value"))
        .to_arrow()
    )
    con.register("cur", arrow)
    con.execute(
        """create or replace temp table sums as
           with k as (
               select case block_id when 'wipo_ip_stats_designs' then 'design_' || design_measure
                   else replace(block_id, 'wipo_ip_stats_', '') end as cblock, *
               from og
           ),
           v as (
               select cblock, 'by_office' as view, geography_source_code as area, class_code, date_key, sum(value) as value
               from k group by all
               union all
               select cblock, 'by_origin', origin_code, class_code, date_key, sum(value) from k group by all
           )
           select * from v
           union all
           select cblock, view, area, '_T', date_key, sum(value) from v where cblock like 'patent%' group by all"""
    )
    con.execute(
        """create or replace temp table cur_found as
           select c.*, n.value as new_value, n.value is not null and n.value = c.value as found
           from cur as c
           left join sums as n
             on n.cblock = c.block_id and n.view = c.measure_codes and n.area = c.geography_source_code
            and n.date_key = c.date_key
            and n.class_code = coalesce(json_extract_string(c.breakdown_json, '$.technology_field'),
                                        json_extract_string(c.breakdown_json, '$.locarno_class'))"""
    )
    return [
        one(con, "select count(*), count(*) filter (where found), (select count(*) from sums) from cur_found"),
        con.execute(
            "select block_id, measure_codes, geography_source_code, breakdown_json, date_key::varchar, value, new_value "
            "from cur_found where not found limit 6"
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
    obs.annotate = lambda *a, **k: None  # the trial writes its own compact annotations
    try:
        runs = {
            "guard": run("--continue-only"),
            "tables_after_guard": (
                sorted(t[1] for t in cat.list_tables(NS) if t[1].startswith(SOURCE + "_"))
                if (NS,) in cat.list_namespaces()
                else []
            ),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        con = connect()
        head = {
            "cleanup_before": before,
            "model_digest": obs.model_digest(SOURCE),
            "duckdb": duckdb.__version__,
            "runs": runs,
            **views(con, cat),
            **common(con),
        }
        annotate("notice", "wipo gold trial: gold", head)
        found = checks(con)
        found["curated_rows_found_misses"] = curated(con, cat)
        annotate("notice", "wipo gold trial: checks", found)
        con.close()
    except Exception:
        annotate("error", "wipo gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "wipo gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
