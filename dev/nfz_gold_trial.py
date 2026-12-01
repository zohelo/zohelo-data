"""Dev trial (scratch only): per-block Gold of the NFZ statistics API, services (#3486).

Runs warehouse/observations.py for nfz_services into the scratch namespace and prefix zz_dev_nfzgold: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver
(expected rows = non-null fields of whole-year, single-record tables), the grain (series_key x date_key), null keys,
unmatched geography codes, units against the unit_map seed rows, Poland's newest values, the part-year tables and
repeated areas left out, and every row of the curated gold.build_nfz_services looked up in the new table by benefit,
field, area, year and value. Reads production Silver, gold.map_geography and the curated build table; writes nothing
outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.nfz_gold_trial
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

NS = "zz_dev_nfzgold"
SOURCE = "nfz_services"
FIELDS = {
    "number_of_hospitalizations": "hospitalisations",
    "number_of_patients": "patients",
    "ratio_of_rehospitalizations": "hospitalisations_per_patient",
    "percentage": "percentage",
    "percentage_of_sections": "percentage_of_section",
    "duration_median_days": "stay_median",
    "duration_mode_days": "stay_mode",
    "average_value_of_hospitalization_pln": "value_per_stay",
    "average_value_of_hospitalization_points": "value_per_stay_points",
    "average_value_of_drg_pln": "value_per_group",
    "average_value_of_drg_points": "value_per_group_points",
}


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
    ((block, item),) = silver.items()
    con.execute(f"create or replace view silver as select * from {files(item['paths'])}")
    return {
        "silver": [block, len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 1)],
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
        "freq": con.execute(
            "select frequency, count(*), min(date_key)::varchar, max(date_key)::varchar from o group by 1 order by 1"
        ).fetchall(),
        "freq_per_measure_max": one(
            con, "select max(n) from (select count(distinct frequency) as n from o group by measure_key)"
        )[0],
        "status": con.execute("select observation_status_key, count(*) from o group by 1 order by 2 desc").fetchall(),
        "zero_nan_inf": one(
            con,
            "select count(*) filter (where value = 0), count(*) filter (where isnan(value)), "
            "count(*) filter (where isinf(value)) from o",
        ),
        "geo": con.execute("select geography_source_code, geography_key, points from g order by 1").fetchall(),
        "areas": con.execute("select geography_key, count(*) from o group by 1 order by 1").fetchall(),
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 3 desc").fetchall(),
        "measure_name_null_or_dup": one(
            con,
            "select count(*) filter (where measure_name is null or unit_name is null), "
            "count(*) - count(distinct measure_key), max(length(measure_key)), "
            "count(*) filter (where contains(measure_key, '|')) from m",
        ),
    }


def checks(con) -> dict:
    nonnull = " + ".join(f"count({c})" for c in FIELDS)
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct unit_key from m").fetchall()}
    return {
        "silver_by_kind": con.execute(
            "select period_kind, area_records = 1, count(*), count(distinct catalog || benefit_code), "
            "min(year), max(year) from silver group by all order by all"
        ).fetchall(),
        "expected_rows": one(
            con, f"select {nonnull} from silver where period_kind = 'year' and area_records = 1"
        )[0],
        "per_field_silver_vs_gold": con.execute(
            "with g as (select split_part(split_part(measure_key, '@', 1), ':', 6) as slug, count(*) as n "
            "from o group by 1), s as (select * from (unpivot (select "
            + ", ".join(f"count({c}) as {slug}" for c, slug in FIELDS.items())
            + " from silver where period_kind = 'year' and area_records = 1) on columns(*) into name slug value n)) "
            "select s.slug, s.n, g.n from s left join g using (slug) order by 1"
        ).fetchall(),
        "part_year_left_out": [
            one(
                con,
                f"select count(*), {nonnull}, count(distinct catalog || benefit_code || year) from silver "
                "where period_kind = 'part_year'",
            ),
            one(
                con,
                "select count(*) from (select distinct catalog, benefit_code, year from silver "
                "where period_kind = 'part_year') as p where exists (select 1 from silver as y where "
                "y.period_kind = 'year' and y.catalog = p.catalog and y.benefit_code = p.benefit_code "
                "and y.year = p.year)",
            )[0],
            con.execute(
                "select period_start::varchar, period_end::varchar, count(*) from silver "
                "where period_kind = 'part_year' group by all order by 3 desc limit 5"
            ).fetchall(),
        ],
        "repeated_areas_left_out": one(
            con,
            f"select count(*), {nonnull}, count(distinct table_id) from silver "
            "where period_kind = 'year' and area_records > 1",
        ),
        "zero_hosp_rows_silver": one(
            con, "select count(*) from silver where period_kind = 'year' and without_hospitalisations"
        )[0],
        "units_without_unit_map": sorted(units - unit_map),
        "benefit_names_per_benefit_max": one(
            con,
            "select max(n) from (select count(distinct benefit_name) as n from silver group by catalog, benefit_code)",
        )[0],
        "poland_newest": con.execute(
            "select measure_key, period_label, value from o where geography_key = 'PL' and ("
            "measure_key like '%:1a:5.51.01.0013001:%' or measure_key like '%:1a:5.51.01.0008013:hospitalisations@A') "
            "qualify row_number() over (partition by measure_key order by date_key desc) = 1 order by 1"
        ).fetchall(),
        "branches_n01_newest": con.execute(
            "select geography_key, value from o where measure_key = "
            "'nfz_services:nfz_services_basic_data:hospitalisations:1a:5.51.01.0013001:hospitalisations@A' "
            "and date_key = (select max(date_key) from o where measure_key like '%:1a:5.51.01.0013001:%') "
            "order by 1"
        ).fetchall(),
        "sum_branches_vs_pl_hosp": one(
            con,
            "with x as (select measure_key, date_key, sum(value) filter (where geography_key <> 'PL') as br, "
            "any_value(value) filter (where geography_key = 'PL') as pl, count(*) filter (where geography_key <> 'PL') "
            "as nb from o where measure_key like '%:hospitalisations@A' group by all) "
            "select count(*), count(*) filter (where nb = 16 and br = pl), count(*) filter (where nb = 16 and br <> pl) "
            "from x where pl is not null",
        ),
    }


def curated(con, cat) -> list:
    """Every row of the curated build_nfz_services looked up in the new table by benefit, field, area, year, value."""
    arrow = (
        cat.load_table(("gold", "build_nfz_services"))
        .scan(selected_fields=("measure_key", "geography_key", "date_key", "value"))
        .to_arrow()
    )
    con.register("cur", arrow)
    con.execute(
        """create or replace temp table cur_found as
           select c.*, n.value as new_value,
                  n.value is not null and abs(n.value - c.value) <= 1e-9 * greatest(1, abs(c.value)) as found
           from cur as c
           left join o as n
             on n.measure_key = 'nfz_services:nfz_services_basic_data:' || split_part(c.measure_key, ':', 3) || ':'
                || split_part(c.measure_key, ':', 2) || ':' || split_part(c.measure_key, ':', 4) || ':'
                || split_part(c.measure_key, ':', 5) || '@A'
            and n.geography_key = c.geography_key and n.date_key = c.date_key"""
    )
    return [
        one(con, "select count(*), count(*) filter (where found) from cur_found"),
        con.execute(
            "select measure_key, geography_key, date_key::varchar, value, new_value from cur_found where not found "
            "limit 6"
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
        annotate("notice", "nfz gold trial: gold", head)
        found = checks(con)
        found["curated_rows_found_misses"] = curated(con, cat)
        annotate("notice", "nfz gold trial: checks", found)
        con.close()
    except Exception:
        annotate("error", "nfz gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "nfz gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
