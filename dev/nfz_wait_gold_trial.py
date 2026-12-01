"""Dev trial (scratch only): per-block Gold of the NFZ waiting times (nfz_waiting_times, PLS-015).

Runs warehouse/observations.py for nfz_waiting_times into the scratch namespace and prefix zz_dev_nfzwait: the
first-load guard, the load, a second run with nothing to do, then checks of the scratch tables against production
Silver (values per statistic, count and sum), the grain (series_key x date_key), null keys, unmatched geography,
units against the unit_map seed rows, spot values for Mazowieckie and the curated counts. Profiles the Silver columns
the rule depends on first (statistics month, computed_update format, average 0 with nobody removed). Reads production
Silver and Gold; writes nothing outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.nfz_wait_gold_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import os
import tempfile
import time
import traceback

import duckdb

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from warehouse import observations as obs

NS = "zz_dev_nfzwait"
SOURCE = "nfz_waiting_times"
TABLE = "nfz_waiting_times_queues"
STAGE = "gold_nfz_waiting_times_build"


def connect():
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "])"


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


def run(*extra: str) -> list:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", NS, "--minutes", "30", *extra])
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
    names = {f"{SOURCE}_{t}" for t in obs.TABLES}
    return {
        **gone,
        "objects_left": left,
        "namespace_left": (NS,) in cat.list_namespaces(),
        "drop_errors": errors[:5],
        "production_gold_tables_of_this_load": sorted(production & names),
    }


def silver_profile(con, cat) -> dict:
    item = obs.silver_blocks(cat, SOURCE)[TABLE]
    con.execute(f"create or replace view q as select * from {files(item['paths'])}")
    with tempfile.TemporaryDirectory() as d:
        import pathlib

        _, geo_map = obs.export_lookups(cat, SOURCE, pathlib.Path(d))
    con.execute("create or replace table geo_map (source_code varchar, geography_key varchar)")
    con.executemany("insert into geo_map values (?, ?)", list(geo_map.items()))
    return {
        "silver_files_rows_mb": [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 2)],
        "geo_map_rows": len(geo_map),
        "rows_queues_snapshot": one(
            con, "select count(*), count(distinct queue_id), min(snapshot_month)::varchar, max(snapshot_month)::varchar from q"
        ),
        "non_null": one(
            con,
            "select count(awaiting), count(removed), count(average_period_days), count(statistics_month), "
            "count(computed_average_period_days), count(computed_update) from q",
        ),
        "statistics_month": con.execute(
            "select statistics_month::varchar, count(*) from q group by 1 order by 2 desc limit 6"
        ).fetchall(),
        "statistics_month_range": one(con, "select min(statistics_month)::varchar, max(statistics_month)::varchar from q"),
        "values_without_month": one(
            con,
            "select count(*) filter (where statistics_month is null and (awaiting is not null or removed is not null "
            "or average_period_days is not null)), count(*) filter (where computed_update is null "
            "and computed_average_period_days is not null) from q",
        ),
        "computed_update_samples": con.execute(
            "select cast(computed_update as varchar), typeof(computed_update) from q where computed_update is not null "
            "using sample 3 rows"
        ).fetchall(),
        "computed_update_unparsed": one(
            con,
            "select count(*) filter (where computed_update is not null and "
            "try_cast(left(cast(computed_update as varchar), 10) as date) is null) from q",
        )[0],
        "computed_month": con.execute(
            "select date_trunc('month', try_cast(left(cast(computed_update as varchar), 10) as date))::varchar, count(*) "
            "from q group by 1 order by 2 desc limit 5"
        ).fetchall(),
        "avg_vs_removed": one(
            con,
            "select count(*) filter (where average_period_days = 0 and removed = 0), "
            "count(*) filter (where average_period_days > 0 and removed = 0), "
            "count(*) filter (where average_period_days = 0 and removed > 0), "
            "count(*) filter (where average_period_days is not null and removed is null), "
            "count(*) filter (where awaiting = 0), count(*) filter (where computed_average_period_days = 0) from q",
        ),
        "negative": one(
            con,
            "select count(*) filter (where awaiting < 0 or removed < 0 or average_period_days < 0 "
            "or computed_average_period_days < 0) from q",
        )[0],
        "province_unmapped": con.execute(
            "select distinct province_code from q where province_code not in (select source_code from geo_map)"
        ).fetchall(),
    }


def stage_profile(con) -> dict:
    with open(f"warehouse/entity/{STAGE}.sql", encoding="utf-8") as fh:
        sql = fh.read()
    con.execute("create or replace temp view silver as select * from q")
    con.execute(f"create or replace temp table st as {sql}")
    return {
        "rows_nullkey_measures_X_dup": one(
            con,
            "select count(*), count(*) filter (where measure_key is null), count(distinct measure_key), "
            "count(*) filter (where geography_key = '_X'), (select count(*) from (select 1 from st "
            "group by measure_key, geography_key, breakdown_json, date_key having count(*) > 1)) from st",
        ),
    }


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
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
        "null_keys": one(
            con,
            "select count(*) from o where series_key is null or measure_key is null or geography_key is null "
            "or date_key is null or frequency is null or value is null or observation_status_key is null",
        )[0],
        "by_measure": con.execute(
            "select split_part(split_part(measure_key, ':', 4), '@', 1), count(*), count(distinct series_key), "
            "min(date_key)::varchar, max(date_key)::varchar, count(*) filter (where value = 0), round(sum(value)) "
            "from o group by 1 order by 1"
        ).fetchall(),
        "series_measures": one(con, "select (select count(*) from s), (select count(*) from m)"),
        "geo": con.execute(
            "select geography_key, count(distinct geography_source_code), sum(points) from g "
            "group by 1 order by 1"
        ).fetchall(),
        "units": con.execute("select unit_key, count(*), sum(points) from m group by 1 order by 1").fetchall(),
        "measure_name_null": one(con, "select count(*) filter (where measure_name is null or unit_name is null) from m")[
            0
        ],
    }


def checks(con) -> dict:
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct split_part(measure_key, ':', 3) from o").fetchall()}
    expected = (
        "select 'awaiting' as stat, count(awaiting) filter (where statistics_month is not null) as n, "
        "sum(awaiting) filter (where statistics_month is not null) as total from q "
        "union all select 'removed', count(removed) filter (where statistics_month is not null), "
        "sum(removed) filter (where statistics_month is not null) from q "
        "union all select 'average_period', count(average_period_days) filter (where statistics_month is not null "
        "and not (average_period_days = 0 and removed = 0)), sum(average_period_days) filter (where "
        "statistics_month is not null and not (average_period_days = 0 and removed = 0)) from q "
        "union all select 'computed_average_period', count(computed_average_period_days) filter (where "
        "try_cast(left(cast(computed_update as varchar), 10) as date) is not null), sum(computed_average_period_days) "
        "filter (where try_cast(left(cast(computed_update as varchar), 10) as date) is not null) from q"
    )
    return {
        "silver_vs_gold_by_statistic": con.execute(
            f"with e as ({expected}), a as (select split_part(split_part(split_part(measure_key, ':', 4), '@', 1), "
            "'.', 1) as stat, count(*) as n, sum(value) as total from o group by 1) "
            "select e.stat, e.n, a.n, e.total, a.total from e left join a using (stat) order by 1"
        ).fetchall(),
        "units": sorted(units),
        "units_without_unit_map": sorted(units - unit_map),
        "total_series": one(con, "select count(*) filter (where is_total), count(*) from s"),
    }


def spot(con, cat) -> dict:
    out = {
        "mazowieckie_case1_sum_awaiting": con.execute(
            "select date_key::varchar, count(*), sum(value) from o where geography_key = 'TERC:14' "
            "and measure_key = 'nfz_waiting_times:nfz_waiting_times_queues:persons:awaiting.case1@M' group by 1 "
            "order by 1 desc limit 2"
        ).fetchall(),
        "largest_queue_mazowieckie": con.execute(
            "select s.breakdown_json, o.date_key::varchar, o.value from o join s using (series_key) "
            "where o.geography_key = 'TERC:14' "
            "and o.measure_key = 'nfz_waiting_times:nfz_waiting_times_queues:persons:awaiting.case1@M' "
            "order by o.value desc limit 1"
        ).fetchall(),
        "silver_same_queue": con.execute(
            "select queue_id, benefit, awaiting, removed, average_period_days, statistics_month::varchar from q "
            "where province_code = '07' and case_code = 1 order by awaiting desc nulls last limit 1"
        ).fetchall(),
    }
    arrow = (
        cat.load_table(("gold", "build_nfz_waiting_times"))
        .scan(selected_fields=("measure_codes", "geography_key", "date_key", "value"))
        .to_arrow()
    )
    con.register("cur", arrow)
    out["curated_persons_awaiting_case1_mazowieckie"] = con.execute(
        "select date_key::varchar, value from cur where geography_key = 'TERC:14' "
        "and measure_codes = 'persons_awaiting|case1' order by date_key desc limit 2"
    ).fetchall()
    return out


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = catalog(), s3()
    before = cleanup(cat, client)
    obs.annotate = lambda *a, **k: None
    try:
        con = connect()
        annotate("notice", "nfz wait gold trial: silver", {"cleanup_before": before, **silver_profile(con, cat)})
        annotate("notice", "nfz wait gold trial: stage on silver", stage_profile(con))
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "nfz wait gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        annotate("notice", "nfz wait gold trial: gold", {**views(con, cat), **common(con)})
        annotate("notice", "nfz wait gold trial: checks", checks(con))
        annotate("notice", "nfz wait gold trial: spot", spot(con, cat))
        con.close()
    except Exception:
        annotate("error", "nfz wait gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "nfz wait gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
