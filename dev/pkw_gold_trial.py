"""Dev trial (scratch only): per-block Gold of PKW election results (#3502).

Runs warehouse/observations.py for pkw into the scratch namespace and prefix zz_dev_pkwgold: the first-load guard, the
load, a second run with nothing to do, then checks of the scratch tables against production Silver (expected rows =
Silver rows with a number and not is_ambiguous, per election, level and measure class), the grain (series_key x
date_key), null keys, unmatched geography codes, units against the unit_map seed rows, Poland's values (national sums of
the President's second round over every area of the gmina files, abroad and ships included), and every row of the
curated gold.build_pkw found in the new tables with the same value. Before the builder runs, the stage SQL is applied
to the Silver files in memory and any repeated series_key x date_key is listed (diagnosis only). Reads production
Silver, gold.map_geography and the curated build table; writes nothing outside the scratch, which it removes. At most
10 annotations. Deleted before merge.

python -m dev.pkw_gold_trial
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

NS = "zz_dev_pkwgold"
SOURCE = "pkw"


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


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


def silver_view(con, cat) -> dict:
    silver = obs.silver_blocks(cat, SOURCE)
    item = silver["pkw_results"]
    con.execute(f"create or replace view silver as select * from {files(item['paths'])}")
    geo = (
        cat.load_table(("gold", "map_geography"))
        .scan(row_filter="source_system == 'pkw'", selected_fields=("source_system", "source_code", "geography_key"))
        .to_arrow()
    )
    con.register("geo_map", geo)
    return {"silver": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)], "geo_map_rows": geo.num_rows}


def stage_profile(con) -> dict:
    """The stage applied in memory to production Silver: rows, repeated keys (diagnosis before the builder)."""
    with open("warehouse/entity/gold_pkw_build.sql", encoding="utf-8") as fh:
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
            "select series_key, date_key::varchar, count(*), min(value), max(value) from stk "
            "group by 1, 2 having count(*) > 1 order by 3 desc limit 3"
        ).fetchall(),
        "max_measure_key_len": one(con, "select max(length(measure_key)) from st")[0],
        "silver_profile": con.execute(
            "select file_kind, measure_code, count(*), count(*) filter (where value is null), "
            "count(*) filter (where is_ambiguous), count(distinct column_label) from silver group by all order by all"
        ).fetchall(),
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute(
        "create or replace view og as select o.*, s.geography_source_code, s.breakdown_json, s.is_total, "
        "split_part(o.measure_key, ':', 3) as unit_code, split_part(o.measure_key, ':', 4) as election_type, "
        "split_part(split_part(o.measure_key, '@', 1), ':', 5) as measure_code "
        "from o join s using (series_key)"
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
            "select frequency, count(*), min(date_key)::varchar, max(date_key)::varchar from o group by 1 order by 1"
        ).fetchall(),
        "status": con.execute("select observation_status_key, count(*) from o group by 1 order by 2 desc").fetchall(),
        "zero_neg_nan": one(
            con,
            "select count(*) filter (where value = 0), count(*) filter (where value < 0), "
            "count(*) filter (where isnan(value) or isinf(value)) from o",
        ),
        "geo_unmatched_kinds": con.execute(
            "select split_part(geography_source_code, ':', 1) || ':' || split_part(geography_source_code, ':', 2), "
            "count(*), sum(points) from g where geography_key = '_X' group by 1 order by 3 desc"
        ).fetchall(),
        "geo_unmatched_not_abroad_ships": con.execute(
            "select geography_source_code, points from g where geography_key = '_X' "
            "and geography_source_code not similar to '(wojewodztwo|powiat|gmina):(abroad|ships):.*' limit 8"
        ).fetchall(),
        "geo_matched_codes": one(
            con, "select count(distinct geography_source_code) from g where geography_key <> '_X'"
        )[0],
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 3 desc").fetchall(),
        "measures_by_election_class": con.execute(
            "select split_part(measure_codes, ':', 1), split_part(measure_codes, ':', 2), count(*), sum(series), "
            "sum(points) from m group by 1, 2 order by 1, 2"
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
        "silver_vs_gold": con.execute(
            "with e as (select election_type, election_date as date_key, "
            "case when measure_code = 'protocol' then 'protocol' else measure_code end as measure_code, "
            "count(*) as silver_rows, count(*) filter (where value is not null and not is_ambiguous) as expected, "
            "sum(value) filter (where value is not null and not is_ambiguous) as silver_sum from silver group by all), "
            "a as (select election_type, date_key, measure_code, count(*) as gold_rows, sum(value) as gold_sum "
            "from og group by all) "
            "select e.election_type, e.date_key::varchar, e.measure_code, silver_rows, expected, gold_rows, "
            "abs(silver_sum - gold_sum) < 1e-6 * greatest(1, abs(silver_sum)) "
            "from e full join a using (election_type, date_key, measure_code) "
            "where expected is distinct from gold_rows or not (abs(silver_sum - gold_sum) < 1e-6 * greatest(1, abs(silver_sum))) "
            "order by 1, 2, 3"
        ).fetchall(),
        "silver_gold_totals": one(
            con,
            "select (select count(*) from silver), "
            "(select count(*) filter (where value is not null and not is_ambiguous) from silver), (select count(*) from o)",
        ),
        "is_total": one(con, "select count(*) filter (where is_total), count(*) filter (where not is_total) from s"),
        "units_without_unit_map": sorted(units - unit_map),
        "pres_r2_national_by_candidate": con.execute(
            "select json_extract_string(breakdown_json, '$.candidate'), geography_key = '_X', sum(value) from og "
            "where measure_code = 'candidate_votes' and date_key = date '2025-06-01' "
            "and ((length(geography_source_code) = 6 and geography_source_code not like '%:%') "
            "or geography_source_code like 'gmina:%') group by 1, 2 order by 1, 2"
        ).fetchall(),
        "poland_sejmik_list_share_top3": con.execute(
            "select json_extract_string(breakdown_json, '$.committee'), value from og where geography_key = 'PL' "
            "and measure_code = 'list_share' and election_type = 'sejmik' "
            "and json_extract_string(breakdown_json, '$.settlement') is null order by value desc limit 3"
        ).fetchall(),
        "warszawa_146501": con.execute(
            "select election_type, date_key::varchar, measure_code, value from og where geography_source_code = '146501' "
            "and measure_code in ('turnout', 'eligible_voters', 'valid_votes') order by 1, 2, 3"
        ).fetchall(),
        "gmina_list_votes_rows": one(
            con,
            "select count(*), count(distinct geography_key) from og where measure_code in ('list_votes', "
            "'candidate_votes') and length(geography_source_code) = 6",
        ),
    }


def curated(con, cat) -> list:
    """Every row of the curated build_pkw found in the new rows (same area, day, measure, breakdown and value)."""
    arrow = (
        cat.load_table(("gold", "build_pkw"))
        .scan(
            selected_fields=(
                "measure_key",
                "geography_source_code",
                "geography_key",
                "breakdown_json",
                "date_key",
                "value",
            )
        )
        .to_arrow()
    )
    con.register("cur", arrow)
    con.execute(
        """create or replace temp table cur_found as
           select c.*, n.value as new_value, n.value is not null and n.value = c.value as found
           from cur as c
           left join og as n
             on n.measure_key = 'pkw:pkw_results:' || split_part(c.measure_key, ':', 3) || ':'
                || split_part(c.measure_key, ':', 2) || ':' || split_part(c.measure_key, ':', 4) || '@D'
            and n.geography_source_code = c.geography_source_code and n.geography_key = c.geography_key
            and n.breakdown_json = c.breakdown_json and n.date_key = c.date_key"""
    )
    return [
        one(
            con,
            "select count(*), count(*) filter (where found), count(*) filter (where new_value is null) from cur_found",
        ),
        con.execute(
            "select measure_key, geography_source_code, breakdown_json, date_key::varchar, value, new_value "
            "from cur_found where not found limit 5"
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
        con = connect()
        pre = {"cleanup_before": before, **silver_view(con, cat), **stage_profile(con)}
        annotate("notice", "pkw gold trial: stage on silver", pre)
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
        head = {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs}
        annotate("notice", "pkw gold trial: runs", head)
        core = {**views(con, cat), **common(con)}
        detail = {k: core.pop(k) for k in ("units", "measures_by_election_class", "geo_unmatched_kinds")}
        annotate("notice", "pkw gold trial: gold", core)
        annotate("notice", "pkw gold trial: measures", detail)
        found = checks(con)
        spot = {
            k: found.pop(k)
            for k in ("pres_r2_national_by_candidate", "poland_sejmik_list_share_top3", "warszawa_146501")
        }
        spot["curated_rows_found_missing_misses"] = curated(con, cat)
        annotate("notice", "pkw gold trial: checks", found)
        annotate("notice", "pkw gold trial: curated and Poland", spot)
        con.close()
    except Exception:
        annotate("error", "pkw gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "pkw gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
