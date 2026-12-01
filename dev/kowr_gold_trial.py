"""Dev trial (scratch only): per-block Gold of the KOWR weekly grain reports (kowr_markets, PLS-033).

Runs warehouse/observations.py for kowr_markets into the scratch namespace and prefix zz_dev_kowrgold: the first-load
guard, the load, a second run with nothing to do, then checks of the scratch tables against production Silver (rows =
prices with a value per table, one-week periods only; value sums per measure), the grain (series_key x date_key), null
keys, unmatched geography codes, units against the unit_map seed rows, spot values for Poland, and every row of the
curated gold.build_kowr_markets found in the FOB block with the same value. The map rows new in this PR (PL, the
member-state names, Średnio w UE) are not in production gold.map_geography yet, so the trial adds them to the exported
geo_map lookup by the macro's rule from production gold.dim_geography. Reads production Silver and Gold; writes nothing
outside the scratch, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.kowr_gold_trial
"""

from __future__ import annotations

import contextlib
import csv
import glob
import os
import pathlib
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

NS = "zz_dev_kowrgold"
SOURCE = "kowr_markets"
STAGES = {
    "kowr_markets_fob_prices": "gold_kowr_markets_build",
    "kowr_markets_eu_prices": "gold_kowr_markets_build_eu",
    "kowr_markets_exchange_offers": "gold_kowr_markets_build_exchange",
}
EU_NAMES = {
    "Austria": "AT", "Belgia": "BE", "Bułgaria": "BG", "Chorwacja": "HR", "Cypr": "CY", "Czechy": "CZ", "Dania": "DK",
    "Estonia": "EE", "Finlandia": "FI", "Francja": "FR", "Grecja": "GR", "Hiszpania": "ES", "Holandia": "NL",
    "Irlandia": "IE", "Litwa": "LT", "Luksemburg": "LU", "Łotwa": "LV", "Malta": "MT", "Niemcy": "DE", "Polska": "PL",
    "Portugalia": "PT", "Rumunia": "RO", "Słowacja": "SK", "Słowenia": "SI", "Szwecja": "SE", "Węgry": "HU",
    "Włochy": "IT",
}  # fmt: skip
ADDED: dict = {}
NEW_ROWS: dict = {}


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


def macro_rows(cat) -> dict:
    """The map rows of macros/sources/kowr_markets.sql by its rule, from production gold.dim_geography."""
    geo = (
        cat.load_table(("gold", "dim_geography"))
        .scan(selected_fields=("geography_key", "iso2", "level_name"))
        .to_arrow()
        .to_pylist()
    )
    by_iso = {g["iso2"]: g["geography_key"] for g in geo if g["level_name"] == "country" and g["iso2"]}
    rows = {code: by_iso[code] for code in ("US", "FR", "PL") if code in by_iso}
    rows.update({name: by_iso[iso] for name, iso in EU_NAMES.items() if iso in by_iso})
    if any(g["geography_key"] == "EUROSTAT:EU27_2020" for g in geo):
        rows["Średnio w UE"] = "EUROSTAT:EU27_2020"
    return rows


_original_export = obs.export_lookups


def export_with_new_rows(cat, source, directory):
    paths, geo_map = _original_export(cat, source, directory)
    ADDED.update({"geo_map_rows_prod": len(geo_map), "prod_rows": dict(sorted(geo_map.items()))})
    geo_map = {**geo_map, **NEW_ROWS}
    table = pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())})
    pq.write_table(table, paths["geo_map"])
    return paths, geo_map


obs.export_lookups = export_with_new_rows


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


def one(con, sql: str):
    return con.execute(sql).fetchall()[0]


def silver_views(con, cat) -> dict:
    silver = obs.silver_blocks(cat, SOURCE)
    out = {}
    for table in STAGES:
        item = silver[table]
        con.execute(f"create or replace view {table} as select * from {files(item['paths'])}")
        out[table] = [len(item["paths"]), item["rows"], round(item["bytes"] / 1e6, 3)]
    NEW_ROWS.update(macro_rows(cat))
    with tempfile.TemporaryDirectory() as d:
        _, geo_map = export_with_new_rows(cat, SOURCE, pathlib.Path(d))
    con.register("geo_map", pa.table({"source_code": list(geo_map), "geography_key": list(geo_map.values())}))
    return {"silver": out, "map_rows_added": len(NEW_ROWS), "geo_map": ADDED}


def stage_profile(con) -> dict:
    out = {}
    for table, stage in STAGES.items():
        with open(f"warehouse/entity/{stage}.sql", encoding="utf-8") as fh:
            sql = fh.read()
        con.execute(f"create or replace temp view silver as select * from {table}")
        con.execute(f"create or replace temp table st_{stage} as {sql}")
        out[table] = one(
            con,
            f"select count(*), count(*) filter (where measure_key is null), count(distinct measure_key), "
            f"count(*) filter (where geography_key = '_X'), "
            f"(select count(*) from (select 1 from st_{stage} group by measure_key, geography_key, "
            f"geography_source_code, breakdown_json, date_key having count(*) > 1)) from st_{stage}",
        )
    out["silver_eu"] = con.execute(
        "select period_end - period_start as days, count(*), count(value), min(period_start)::varchar, "
        "max(period_start)::varchar from kowr_markets_eu_prices group by 1 order by 1"
    ).fetchall()
    out["silver_eu_flags"] = con.execute(
        "select value_flag, count(*) from kowr_markets_eu_prices group by 1 order by 1"
    ).fetchall()
    out["silver_exchange"] = con.execute(
        "select period_end - period_start as days, count(*), count(price_min) + count(price_max) + count(price_avg), "
        "list(distinct commodity_name order by commodity_name) from kowr_markets_exchange_offers group by 1 order by 1"
    ).fetchall()
    out["silver_fob"] = one(
        con,
        "select count(*), count(value), min(quote_date)::varchar, max(quote_date)::varchar "
        "from kowr_markets_fob_prices",
    )
    out["eu_countries_unmatched"] = con.execute(
        "select distinct country_name from kowr_markets_eu_prices where country_name not in "
        "(select source_code from geo_map) order by 1"
    ).fetchall()
    return out


def views(con, cat) -> dict:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, NS).items()}
    for name, short in (("observations", "o"), ("series", "s"), ("measures", "m"), ("geography", "g")):
        paths = [p for h in state[name].values() for p in h["paths"]]
        con.execute(f"create or replace view {short} as select * from {files(paths)}")
    con.execute("create or replace view og as select o.*, s.geography_source_code from o join s using (series_key)")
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
        "by_block": con.execute(
            "select block_id, frequency, count(*), count(distinct series_key), count(distinct measure_key), "
            "min(date_key)::varchar, max(date_key)::varchar, count(*) filter (where value = 0) "
            "from o group by 1, 2 order by 1"
        ).fetchall(),
        "monday_check": one(con, "select count(*) filter (where frequency = 'W' and dayofweek(date_key) <> 1) from o")[
            0
        ],
        "geo": con.execute(
            "select geography_key = '_X', count(distinct geography_source_code), sum(points) from g group by 1"
        ).fetchall(),
        "geo_unmatched": con.execute(
            "select geography_source_code, sum(points) from g where geography_key = '_X' group by 1 order by 1"
        ).fetchall(),
        "eu_avg_area": con.execute(
            "select distinct geography_key from og where geography_source_code = 'Średnio w UE'"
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
    units = {r[0] for r in con.execute("select distinct split_part(measure_key, ':', 3) from o").fetchall()}
    expected = (
        "select 'kowr_markets_fob_prices' as block_id, commodity_code || '.' || market_code as codes, "
        "count(value) as n, sum(value) as total from kowr_markets_fob_prices group by all "
        "union all select 'kowr_markets_eu_prices', commodity_code, count(value), sum(value) "
        "from kowr_markets_eu_prices where period_end - period_start = 6 group by all "
        "union all select 'kowr_markets_exchange_offers', commodity_name || '.' || stat, count(price), sum(price) "
        "from (select commodity_name, unnest(['min', 'max', 'avg']) as stat, "
        "unnest([price_min, price_max, price_avg]) as price from kowr_markets_exchange_offers "
        "where period_end - period_start = 6) group by all"
    )
    return {
        "silver_vs_gold_by_block": con.execute(
            f"with e as ({expected}), a as (select block_id, count(*) as n, sum(value) as total from o group by 1) "
            "select e.block_id, sum(e.n), any_value(a.n), round(sum(e.total), 2), round(any_value(a.total), 2) "
            "from e join a using (block_id) group by 1 order by 1"
        ).fetchall(),
        "excluded_two_week": one(
            con,
            "select (select count(value) from kowr_markets_eu_prices where period_end - period_start <> 6), "
            "(select count(price_min) + count(price_max) + count(price_avg) from kowr_markets_exchange_offers "
            "where period_end - period_start <> 6)",
        ),
        "units": sorted(units),
        "units_without_unit_map": sorted(units - unit_map),
        "total_series": one(con, "select count(*) filter (where is_total), count(*) from s"),
    }


def spot(con, cat) -> dict:
    out = {
        "poland_eu_wheat_latest": con.execute(
            "select period_label, value from og where geography_key = 'PL' "
            "and measure_key = 'kowr_markets:kowr_markets_eu_prices:EUR_T:wheat@W' order by date_key desc limit 3"
        ).fetchall(),
        "eu_avg_wheat_latest": con.execute(
            "select period_label, value from og where geography_source_code = 'Średnio w UE' "
            "and measure_key = 'kowr_markets:kowr_markets_eu_prices:EUR_T:wheat@W' order by date_key desc limit 2"
        ).fetchall(),
        "exchange_milling_wheat_latest": con.execute(
            "select period_label, split_part(split_part(measure_key, '.', 2), '@', 1), value from og "
            "where measure_key like 'kowr_markets:kowr_markets_exchange_offers:PLN_T:milling_wheat.%' "
            "and date_key = (select max(date_key) from o where block_id = 'kowr_markets_exchange_offers') order by 2"
        ).fetchall(),
    }
    arrow = (
        cat.load_table(("gold", "build_kowr_markets"))
        .scan(selected_fields=("measure_codes", "geography_key", "date_key", "value"))
        .to_arrow()
    )
    con.register("cur", arrow)
    out["curated_found"] = one(
        con,
        "select count(*), count(n.value), count(*) filter (where n.value = c.value) from cur as c "
        "left join og as n on n.block_id = 'kowr_markets_fob_prices' "
        "and n.measure_key = 'kowr_markets:kowr_markets_fob_prices:EUR_T:' || c.measure_codes || '@D' "
        "and n.geography_key = c.geography_key and n.date_key = c.date_key",
    )
    return out


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = catalog(), s3()
    before = cleanup(cat, client)
    obs.annotate = lambda *a, **k: None
    try:
        con = connect()
        pre = {"cleanup_before": before, **silver_views(con, cat)}
        annotate("notice", "kowr gold trial: silver and map", pre)
        annotate("notice", "kowr gold trial: stages on silver", stage_profile(con))
        runs = {
            "guard": run("--continue-only"),
            "load": run(),
            "again": run(),
            "again_continue_only": run("--continue-only"),
        }
        annotate(
            "notice",
            "kowr gold trial: runs",
            {"model_digest": obs.model_digest(SOURCE), "duckdb": duckdb.__version__, "runs": runs},
        )
        annotate("notice", "kowr gold trial: gold", {**views(con, cat), **common(con)})
        annotate("notice", "kowr gold trial: checks", checks(con))
        annotate("notice", "kowr gold trial: Poland and curated", spot(con, cat))
        con.close()
    except Exception:
        annotate("error", "kowr gold trial: failed", {"traceback": traceback.format_exc()[-3000:]})
        raise
    finally:
        annotate("notice", "kowr gold trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
