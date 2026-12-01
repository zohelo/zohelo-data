"""Dev trial (scratch only): per-block Gold of NBP monetary statistics, nbp_monetary (#3496).

Runs warehouse/observations.py for nbp_monetary into the scratch namespace and prefix zz_dev_nbpmongold: the
first-load guard, the load, a second run with nothing to do, then checks of the scratch tables against production
Silver (expected rows = Silver rows with status ok, a finite value and a month ending by the version day, per
workbook), the grain (series_key x date_key), null keys, units against the unit_map seed rows, the repeated item
codes, Poland's newest values, and every row of the curated gold.build_nbp_monetary looked up in the new table by
workbook, sheet, table, item code, month and value. Production has no silver.nbp_monetary_series yet (the source's
first run of 30 Nov ended at Bronze; Silver is built by the Sunday platform run), so the trial builds it from
production bronze.nbp_monetary_cells with the Silver SQL of main (and its yml tests) into the scratch namespace
zz_dev_nbpmonsilver, and points the builder's entry at that table. Reads production Bronze and the curated build
table; writes nothing outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.nbp_monetary_gold_trial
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
import yaml

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_nbpmongold"
SOURCE = "nbp_monetary"
SILVER_NS = "zz_dev_nbpmonsilver"
SM = "nbp_monetary_series"
ROOT = Path(__file__).resolve().parents[1]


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


def drop_silver(cat) -> int:
    dropped = 0
    if (SILVER_NS,) in cat.list_namespaces():
        for t in cat.list_tables(SILVER_NS):
            with contextlib.suppress(Exception):
                cat.drop_table(t)
                dropped += 1
        with contextlib.suppress(Exception):
            cat.drop_namespace(SILVER_NS)
    return dropped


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


def build_silver(cat) -> dict:
    """silver.nbp_monetary_series of main, built from production Bronze into SILVER_NS; the builder reads it."""
    started = time.monotonic()
    con = duckdb.connect()
    with contextlib.suppress(Exception):
        con.execute("SET produce_arrow_string_view = false")
    bronze = cat.load_table(("bronze", "nbp_monetary_cells")).scan().to_arrow()
    con.register("b", bronze)
    sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {"nbp_monetary_cells": "b"})
    con.execute("create table b_silver as " + sql)
    tests = yml_tests(con)
    # the curated stage of main on the same Silver (production has no gold.build_nbp_monetary yet either)
    cur_sql = render(ROOT / "warehouse/models/gold/poc_build_nbp_monetary.sql", {SM: "b_silver"})
    cur = con.sql(f"select measure_key, geography_key, date_key, value from ({cur_sql})").arrow()
    CURATED_ROWS.append(cur.read_all() if hasattr(cur, "read_all") else cur)
    arrow = con.sql("select * from b_silver").arrow()
    arrow = arrow.read_all() if hasattr(arrow, "read_all") else arrow  # duckdb 2.0 returns a reader
    if (SILVER_NS,) not in cat.list_namespaces():
        cat.create_namespace(SILVER_NS)
    table = cat.create_table((SILVER_NS, SM), schema=arrow.schema)
    table.append(arrow)
    obs.SOURCES[SOURCE]["tables"] = {SM: ((SILVER_NS, SM), obs.SOURCES[SOURCE]["tables"][SM][1])}
    out = {
        "bronze_rows": bronze.num_rows,
        "bronze_versions": con.sql(
            "select string_agg(distinct entity || '=' || source_version, ' ' order by entity || '=' || source_version) "
            "from b"
        ).fetchall()[0][0],
        "silver_rows": arrow.num_rows,
        "silver_yml_test_failures": tests,
        "seconds": round(time.monotonic() - started),
    }
    con.close()
    return out


def cleanup(cat, client) -> dict:
    gone = {"tables": 0, "objects": 0, "silver_tables": drop_silver(cat)}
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


# the curated items of poc_build_nbp_monetary: measure code -> workbook, sheet, table, item code
CURATED = {
    "m3": ("podaz_bilansowa", "AM", 1, "23", "M3"),
    "m2": ("podaz_bilansowa", "AM", 1, "19", "M2"),
    "m1": ("podaz_bilansowa", "AM", 1, "11", "M1"),
    "currency_in_circulation": (
        "podaz_bilansowa",
        "AM",
        1,
        "1",
        "Currency in circulation (excluding MFIs' vault cash)",
    ),
    "m3_growth_transactions": ("podaz_bilansowa", "AM_12MP", 1, "21", "M3 > transactions"),
    "household_loans": ("nalez_zobow_mif", "MIF_N_GD", 1, "7", "Loans > total"),
    "nfc_loans": ("nalez_zobow_mif", "MIF_N_P", 1, "7", "Loans > total"),
    "household_deposits": (
        "nalez_zobow_mif",
        "MIF_Z_GD",
        1,
        "18",
        "MFIs deposits and other liabilities to households > total",
    ),
    "nfc_deposits": (
        "nalez_zobow_mif",
        "MIF_Z_P",
        1,
        "17",
        "MFIs deposits and other liabilities to non-financial corporations > total",
    ),
}
CURATED_ROWS: list = []
VDAY = "coalesce(cast(try_strptime(left(source_version, 8), '%Y%m%d') as date), period_end)"


def checks(con) -> dict:
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct unit_key from m").fetchall()}
    ok = "cell_status = 'ok' and value is not null and not isnan(value) and not isinf(value)"
    return {
        "silver": one(
            con,
            "select count(*), count(value), count(distinct entity), count(distinct entity || sheet_name), "
            "min(period_date)::varchar, max(period_date)::varchar, count(distinct source_version) from silver",
        ),
        "cell_status_silver": con.execute(
            "select cell_status, count(*), count(value) from silver group by 1 order by 2 desc"
        ).fetchall(),
        "expected_rows": one(con, f"select count(*) from silver where {ok} and period_end <= {VDAY}")[0],
        "after_version_day": one(con, f"select count(*) from silver where {ok} and period_end > {VDAY}")[0],
        "by_entity_silver_vs_gold": con.execute(
            f"with s as (select entity, count(*) as n from silver where {ok} group by 1), "
            "g as (select split_part(measure_key, ':', 4) as entity, count(*) as n, count(distinct measure_key) as k "
            "from o group by 1) select s.entity, s.n, g.n, g.k from s full join g using (entity) order by 1"
        ).fetchall(),
        "versions": con.execute(
            "select entity, any_value(source_version), max(period_date)::varchar from silver group by 1 order by 1"
        ).fetchall(),
        "repeated_codes": one(
            con,
            "select count(*), count(distinct entity || sheet_name || table_no || item_code), "
            "count(distinct entity || sheet_name) from (select distinct entity, sheet_name, table_no, item_code, "
            "item_label from silver where code_repeated)",
        ),
        "measures_with_label": one(
            con, "select count(*) from m where length(measure_key) - length(replace(measure_key, ':', '')) > 6"
        )[0],
        "units_without_unit_map": sorted(units - unit_map),
        "names_per_measure_max": one(
            con, "select max(n) from (select count(distinct measure_name) as n from m group by measure_key)"
        )[0],
        "zeros": one(con, "select count(*) from o where value = 0")[0],
        "zeros_silver": one(con, f"select count(*) from silver where {ok} and value = 0")[0],
        "measure_key_samples": [
            r[0] for r in con.execute("select measure_key from m order by length(measure_key) desc limit 2").fetchall()
        ],
    }


def curated(con, cat) -> dict:
    """Every row of the curated build_nbp_monetary (main's SQL on the trial's Silver) looked up in the new table;
    Poland's newest curated values."""
    con.register("cur", CURATED_ROWS[0])
    con.execute("create or replace temp table cmap (measure_code varchar, codes varchar, label varchar)")
    for code, (entity, sheet, table_no, item, label) in CURATED.items():
        con.execute("insert into cmap values (?, ?, ?)", [code, f"{entity}:{sheet}:{table_no}:{item}", label])
    con.execute(
        """create or replace temp table cur_found as
           select c.*, x.codes, n.value as new_value,
                  n.value is not null and abs(n.value - c.value) <= 1e-9 * greatest(1, abs(c.value)) as found
           from cur as c
           left join cmap as x on x.measure_code = split_part(c.measure_key, ':', 4)
           left join m as mm on mm.measure_codes = x.codes and starts_with(mm.measure_name, x.label || ' — ')
           left join o as n
             on n.measure_key = mm.measure_key and n.geography_key = c.geography_key and n.date_key = c.date_key"""
    )
    return {
        "curated_rows_found": one(con, "select count(*), count(*) filter (where found) from cur_found"),
        "misses": con.execute(
            "select measure_key, date_key::varchar, value, new_value from cur_found where not found limit 6"
        ).fetchall(),
        "poland_newest": con.execute(
            "select split_part(measure_key, ':', 4), date_key::varchar, value from cur_found "
            "qualify date_key = max(date_key) over (partition by measure_key) order by 1"
        ).fetchall(),
    }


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
        silver_build = build_silver(cat)
        annotate("notice", "nbp monetary gold trial: silver", silver_build)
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
        annotate("notice", "nbp monetary gold trial: gold", head)
        annotate("notice", "nbp monetary gold trial: checks", checks(con))
        annotate("notice", "nbp monetary gold trial: curated", curated(con, cat))
        con.close()
    except Exception:
        annotate("error", "nbp monetary gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "nbp monetary gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
