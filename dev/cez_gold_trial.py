"""Dev trial (scratch only): per-block Gold of the Centrum e-Zdrowia MZ-06 and MZ-11 statements (#3523).

Production has Bronze (Pipeline run 46635248473, 1 Dec) but no silver.cez_care_values yet, so the trial first builds
main's Silver model from production Bronze into zz_dev_cezsilver (with the model's yml tests and the data test
cez_care_values_complete) and points the builder at it. The source's map rows are taken from production
gold.map_geography; any row of the macro's rule missing there is added from production gold.dim_geography (reported).
Then warehouse/observations.py for cez_care_reports into the scratch namespace and prefix zz_dev_cezgold: the
first-load guard, the load, a second run with nothing to do; then checks of the scratch tables against the Silver
build (rows and sums per table), the grain (series_key x date_key), null keys, unmatched geography, units against the
unit_map seed rows, each condition-table position's heading against its place in the group run, published total =
sum of the age columns, every row of the curated poc_build_cez_care_reports (rendered on the same Silver) found with
the same value, and spot values for Poland. Reads production Bronze and Gold; writes nothing outside the two scratch
namespaces, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.cez_gold_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import os
from pathlib import Path
import re
import tempfile
import time
import traceback

import duckdb
import jinja2
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_cezgold"
SOURCE = "cez_care_reports"
TABLE = "cez_care_values"
PREFIX = "cez_care_reports:cez_care_values:number:"
SILVER_NS = "zz_dev_cezsilver"
ROOT = Path(__file__).resolve().parents[1]
CURATED: list = []
NEW_ROWS: dict = {}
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


def arrow_of(rel):
    out = rel.arrow()
    return out.read_all() if hasattr(out, "read_all") else out  # duckdb 2.0 returns a reader


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


def macro_rows(cat) -> dict:
    """The map rows of macros/sources/cez_care_reports.sql by its rule, from production gold.dim_geography."""
    geo = (
        cat.load_table(("gold", "dim_geography"))
        .scan(selected_fields=("geography_key", "terc_code", "name_pl", "level_name"))
        .to_arrow()
        .to_pylist()
    )
    rows = {"PL": "PL"}
    for g in geo:
        if g["level_name"] == "powiat" and g["terc_code"]:
            rows[g["terc_code"][:4]] = g["geography_key"]
        elif g["level_name"] == "wojewodztwo" and g["name_pl"]:
            rows[g["name_pl"].upper()] = g["geography_key"]
    return rows


_original_export = obs.export_lookups


def export_with_rule_rows(cat, source, directory):
    paths, geo_map = _original_export(cat, source, directory)
    missing = {k: v for k, v in NEW_ROWS.items() if k not in geo_map}
    differ = {k: [geo_map[k], v] for k, v in NEW_ROWS.items() if k in geo_map and geo_map[k] != v}
    ADDED.update({"prod_rows": len(geo_map), "added_by_rule": len(missing), "prod_differs_from_rule": differ})
    geo_map = {**missing, **geo_map}
    pq.write_table(pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}), paths["geo_map"])
    return paths, geo_map


obs.export_lookups = export_with_rule_rows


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
    sql = render(ROOT / "warehouse/tests/cez_care_values_complete.sql", {TABLE: "b_silver"})
    failures["cez_care_values_complete"] = [r[0] for r in con.execute(sql).fetchall()][:5]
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
    """silver.cez_care_values of main, built from production Bronze into SILVER_NS; the builder reads it."""
    started = time.monotonic()
    con = duckdb.connect()
    with contextlib.suppress(Exception):
        con.execute("SET produce_arrow_string_view = false")
    bronze = cat.load_table(("bronze", "cez_care_reports_cells")).scan().to_arrow()
    con.register("b", bronze)
    sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{TABLE}.sql", {"cez_care_reports_cells": "b"})
    con.execute("create table b_silver as " + sql)
    tests = yml_tests(con)
    NEW_ROWS.update(macro_rows(cat))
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
        ROOT / "warehouse/models/gold/poc_build_cez_care_reports.sql", {TABLE: "b_silver", "poc_map_geography": "gm"}
    )
    CURATED.append(arrow_of(con.sql(f"select measure_codes, geography_key, date_key, value from ({cur_sql})")))
    arrow = arrow_of(con.sql("select * from b_silver"))
    if (SILVER_NS,) not in cat.list_namespaces():
        cat.create_namespace(SILVER_NS)
    table = cat.create_table((SILVER_NS, TABLE), schema=arrow.schema)
    table.append(arrow)
    obs.SOURCES[SOURCE]["tables"] = {TABLE: ((SILVER_NS, TABLE), obs.SOURCES[SOURCE]["tables"][TABLE][1])}
    out = {
        "bronze_rows": bronze.num_rows,
        "bronze_entities": one(con, "select count(distinct entity), count(distinct raw_sha256) from b"),
        "silver_rows": arrow.num_rows,
        "silver_yml_and_data_test_failures": tests,
        "curated_rows": CURATED[0].num_rows,
        "geo_map": ADDED,
        "seconds": round(time.monotonic() - started),
    }
    con.close()
    return out


def run(*extra: str) -> list:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", NS, "--minutes", "40", *extra])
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
    names = [f"{SOURCE}_{t}" for t in obs.TABLES]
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
        "production_gold_tables_of_this_load": sorted(production & set(names)),
    }


def silver_view(con, cat) -> dict:
    item = obs.silver_blocks(cat, SOURCE)[TABLE]
    con.execute(f"create or replace view silver as select * from {files(item['paths'])}")
    with tempfile.TemporaryDirectory() as d:
        _, geo_map = obs.export_lookups(cat, SOURCE, Path(d))
    con.register("geo_map", pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}))
    return {"silver": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)], "geo_map_rows": len(geo_map)}


def stage_profile(con) -> dict:
    sql = (ROOT / "warehouse/entity/gold_cez_care_reports_build.sql").read_text(encoding="utf-8")
    con.execute(f"create or replace temp table st as {sql}")
    con.execute(
        "create or replace temp view stk as select *, measure_key || '|' || geography_key || "
        "case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end || '|' || "
        "breakdown_json as series_key from st"
    )
    # Each condition-table position's heading (every year; Silver keeps one heading_key per position) against its
    # place in the run: 0 total ('ogolem'), then the age bands, last the first-time column.
    guard = con.execute(
        """
        with h as (
            select distinct table_code, column_number, heading_key,
                case table_code when 'conditions_children' then 7 else 6 end as n
            from silver where table_code like 'conditions_%'
        ),
        s as (select *, (column_number - 2) % n as slot, (column_number - 2) // n + 1 as grp from h),
        e as (
            select *, case
                when slot = 0 then heading_key like '%ogolem%'
                when slot = n - 1 then heading_key like '%pierwszy%' or heading_key like '%okresie sprawozdawczym%'
                when table_code = 'conditions_children' then regexp_matches(heading_key, 'wieku (lat )?' ||
                    ['0 2', '3 4', '5 9', '10 14', '15 18'][slot])
                else regexp_matches(heading_key, 'wieku ' || ['19 34', '35 54', '55 64', '65 i wiecej'][slot])
            end as slot_ok
            from s
        ),
        g as (select table_code, grp, split_part(heading_key, ' ', 1) as code from e where slot = 0)
        select e.table_code, e.column_number, e.slot, e.slot_ok, split_part(e.heading_key, ' ', 1) = g.code as code_ok,
            left(e.heading_key, 50)
        from e join g using (table_code, grp)
        where not e.slot_ok or split_part(e.heading_key, ' ', 1) <> g.code
        order by 1, 2
        """
    ).fetchall()
    return {
        "stage_rows": one(con, "select count(*) from st")[0],
        "silver_rows_ok": one(con, "select count(*), count(*) filter (where value_status = 'ok') from silver"),
        "stage_dup_keys": one(
            con, "select count(*) from (select 1 from stk group by series_key, date_key having count(*) > 1)"
        )[0],
        "measures_per_table": con.execute(
            "select split_part(measure_codes, '.', 1), count(distinct measure_key), count(*) from st group by 1 "
            "order by 1"
        ).fetchall(),
        "names_per_key_max": one(
            con, "select max(n) from (select count(distinct measure_name) as n from st group by measure_key)"
        )[0],
        "heading_guard_exceptions": guard,
        "condition_groups": con.execute(
            "select split_part(measure_codes, '.', 1), count(distinct split_part(measure_codes, '.', 2)), "
            "string_agg(distinct regexp_extract(measure_name, 'ICD-10 (.*?) \\(columns', 1), ' | ') "
            "from st where measure_codes like 'conditions_%' group by 1"
        ).fetchall(),
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, s.breakdown_json from o join s "
        "using (series_key)"
    )
    return {"gold_kb": {n: round(sum(h["bytes"] for h in s.values()) / 1e3, 1) for n, s in state.items()}}


def common(con) -> dict:
    rows, dup = one(
        con,
        "select coalesce(sum(n), 0), count(*) filter (where n > 1) "
        "from (select count(*) as n from o group by series_key, date_key)",
    )
    return {
        "rows": rows,
        "dup_series_x_date": dup,
        "series_measures": one(con, "select count(distinct series_key), count(distinct measure_key) from o"),
        "null_keys": one(
            con,
            "select count(*) from o where series_key is null or measure_key is null or geography_key is null "
            "or date_key is null or frequency is null or value is null or observation_status_key is null",
        )[0],
        "by_period": con.execute(
            "select period_label, date_key::varchar, frequency, count(*), count(*) filter (where value = 0) from o "
            "group by all order by 2, 1"
        ).fetchall(),
        "geo": con.execute(
            "select geography_key = '_X', count(distinct geography_source_code), sum(points) from g group by 1"
        ).fetchall(),
        "geo_unmatched": con.execute(
            "select geography_source_code, sum(points) from g where geography_key = '_X' group by 1 order by 1 limit 10"
        ).fetchall(),
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 1").fetchall(),
        "total_series": one(con, "select count(*) filter (where is_total), count(*) from s"),
        "measure_name_null": one(con, "select count(*) filter (where measure_name is null) from m")[0],
    }


def checks(con) -> dict:
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct split_part(measure_key, ':', 3) from o").fetchall()}
    return {
        "silver_vs_gold_by_table": con.execute(
            "with e as (select table_code, count(value) as n, sum(value) as t from silver group by 1), "
            "a as (select split_part(split_part(measure_key, ':', 4), '.', 1) as table_code, count(*) as n, "
            "sum(value) as t from o group by 1) "
            "select e.table_code, e.n, a.n, e.t = a.t from e full join a using (table_code) order by 1"
        ).fetchall(),
        "units": sorted(units),
        "units_without_unit_map": sorted(units - unit_map),
        "age_total_vs_sum": one(
            con,
            "with p as (select measure_key, geography_key, date_key, "
            'sum(value) filter (where breakdown_json <> \'{"age":"_T"}\') as ages, '
            'max(value) filter (where breakdown_json = \'{"age":"_T"}\') as total from og '
            "where measure_key like '%.persons@A' group by all) "
            "select count(*), count(*) filter (where ages = total), count(*) filter (where ages <> total), "
            "max(abs(ages - total)) from p",
        ),
        "first_time_above_total": one(
            con,
            "select count(*) from og as f join og as t on t.measure_key = replace(f.measure_key, '.first_time@', "
            "'.persons@') and t.geography_key = f.geography_key and t.date_key = f.date_key "
            "and t.breakdown_json = '{\"age\":\"_T\"}' where f.measure_key like '%.first_time@A' and f.value > t.value",
        )[0],
        "adults_g01": con.execute(
            "select split_part(measure_key, ':', 4), breakdown_json, value from og where geography_key = 'PL' "
            "and date_key = '2023-01-01' and measure_key like '%conditions_adults.g01.%' order by 1, 2"
        ).fetchall(),
    }


def spot(con) -> dict:
    con.register("cur", CURATED[0])
    curated = one(
        con,
        "select count(*), count(n.value), count(*) filter (where n.value = c.value) from cur as c "
        f"left join o as n on n.measure_key = '{PREFIX}' || regexp_replace(c.measure_codes, '_c([0-9]+)$', '.c\\1') "
        "|| '@A' and n.geography_key = c.geography_key and n.date_key = c.date_key",
    )
    q = (
        "select split_part(split_part(measure_key, ':', 4), '@', 1), any_value(left(m.measure_name, 140)), "
        "string_agg(period_label || '=' || cast(value as bigint), ' ' order by date_key) "
        "from og join m using (measure_key) where geography_key = '{geo}' and measure_key like '%{like}%' "
        "and breakdown_json in ('{{}}', '{{\"age\":\"_T\"}}') group by 1 order by 1"
    )
    return {
        "curated_found_same_value": curated,
        "pl_hypertension_adults": con.execute(q.format(geo="PL", like="conditions_adults.g13.")).fetchall(),
        "pl_asthma_children": con.execute(q.format(geo="PL", like="conditions_children.g13.")).fetchall(),
        "pl_phc_declared": con.execute(q.format(geo="PL", like="phc_declarations.c02")).fetchall(),
        "warszawa_asthma_children": con.execute(
            q.format(geo="TERC:1465", like="conditions_children.g13.persons")
        ).fetchall()
        or con.execute("select distinct geography_key from og where geography_source_code = '1465'").fetchall(),
    }


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = catalog(), s3()
    before = cleanup(cat, client)
    obs.annotate = lambda *a, **k: None
    try:
        con = connect()
        pre = {"cleanup_before": before, "built_silver": build_silver(cat)}
        pre.update(silver_view(con, cat))
        annotate("notice", "cez gold trial: silver and map", pre)
        annotate("notice", "cez gold trial: stage on silver", stage_profile(con))
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "cez gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        annotate("notice", "cez gold trial: gold", {**views(con, cat), **common(con)})
        annotate("notice", "cez gold trial: checks", checks(con))
        annotate("notice", "cez gold trial: curated and Poland", spot(con))
        con.close()
    except Exception:
        annotate("error", "cez gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "cez gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
