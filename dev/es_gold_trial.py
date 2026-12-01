"""Dev trial (scratch only): per-block Gold of the World Bank Enterprise Surveys (#3488).

Runs warehouse/observations.py for world_bank_es into the scratch namespace and prefix zz_dev_esgold: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver
(expected rows = Silver rows with a finite value, no F flag, year not after the version year), the grain
(series_key x date_key), null keys, unmatched geography codes, units against the unit_map seed rows, Poland's
values, and every row of the curated gold.build_world_bank_es looked up in the new table by indicator, area, year and
value. Reads production Silver, gold.map_geography and the curated build table; writes nothing outside the scratch,
which it removes. At most 10 annotations. Deleted before merge.

python -m dev.es_gold_trial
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

NS = "zz_dev_esgold"
SOURCE = "world_bank_es"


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
    unit_map = set()
    for f in glob.glob("warehouse/seed_rows/unit_map/*.csv"):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["source_system"] == SOURCE and not r["measure_key_pattern"]:
                    unit_map.add(r["unit_code"])
    units = {r[0] for r in con.execute("select distinct unit_key from m").fetchall()}
    vy = "try_cast(nullif(regexp_extract(source_version, '(19|20)\\d{2}'), '') as integer)"
    return {
        "silver": one(
            con,
            "select count(*), count(value), count(distinct indicator), count(distinct ref_area), min(year), "
            "max(year), count(distinct source_version), any_value(source_version) from silver",
        ),
        "expected_rows": one(
            con,
            "select count(*) from silver where value is not null and not isnan(value) and not isinf(value) "
            f"and year is not null and coalesce(obs_status, 'A') <> 'F' and ({vy} is null or year <= {vy})",
        )[0],
        "silver_by_family_vs_gold": con.execute(
            "with s as (select left(indicator, 8) as fam, count(*) as n from silver where value is not null "
            "group by 1), g as (select left(split_part(split_part(measure_key, '@', 1), ':', 4), 8) as fam, "
            "count(*) as n from o group by 1) select s.fam, s.n, g.n from s left join g using (fam) order by 1"
        ).fetchall(),
        "is_total": one(con, "select count(*) filter (where is_total), count(*) filter (where not is_total) from s"),
        "breakdown_dims": con.execute(
            "select count(distinct comp_breakdown_1), count(distinct comp_breakdown_2), "
            "count(distinct comp_breakdown_3), count(distinct sex || age || urbanisation) from silver"
        ).fetchall(),
        "units_without_unit_map": sorted(units - unit_map),
        "labels_per_indicator_max": one(
            con,
            "select max(a), max(b) from (select count(distinct indicator_label) as a, "
            "count(distinct unit_measure_label) as b from silver group by indicator, unit_measure)",
        ),
        "units_per_indicator_max": one(
            con, "select max(n) from (select count(distinct unit_measure) as n from silver group by indicator)"
        )[0],
        "obs_status_silver": con.execute(
            "select obs_status, count(*) from silver group by 1 order by 2 desc"
        ).fetchall(),
        "poland": con.execute(
            "select split_part(o.measure_key, ':', 4), s.breakdown_json, o.period_label, o.value from o "
            "join s using (series_key) where o.geography_key = 'PL' and split_part(o.measure_key, ':', 4) in "
            "('WB_ES_T_GRAFT3', 'WB_ES_T_FIN16') and o.date_key = (select max(date_key) from o "
            "where geography_key = 'PL') and (s.is_total or s.breakdown_json like '%WB_ES_SIZE%') order by 1, 2 limit 8"
        ).fetchall(),
        "poland_rows_series": one(
            con,
            "select count(*), count(distinct series_key), string_agg(distinct period_label, ',' order by period_label) "
            "from o where geography_key = 'PL'",
        ),
    }


def curated(con, cat) -> list:
    """Every row of the curated build_world_bank_es looked up in the new table by indicator, area, year, value."""
    arrow = (
        cat.load_table(("gold", "build_world_bank_es"))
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
             on n.measure_key = 'world_bank_es:world_bank_es_observations:' || split_part(c.measure_key, ':', 3)
                || ':' || split_part(c.measure_key, ':', 4) || '@A'
            and n.geography_key = c.geography_key and n.date_key = c.date_key
            and n.series_key like '%|{"comp_breakdown_1": "_T", "comp_breakdown_2": "_T", "comp_breakdown_3": "_T"}'"""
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
        annotate("notice", "es gold trial: gold", head)
        found = checks(con)
        found["curated_rows_found_misses"] = curated(con, cat)
        annotate("notice", "es gold trial: checks", found)
        con.close()
    except Exception:
        annotate("error", "es gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "es gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
