"""Dev trial (scratch only) of #2904: World Bank GEM, every series for every economy in country-group requests.

Landing twice into zz_dev_gem_full/01_landing (the second run must land nothing), verify; Bronze twice into
namespace zz_dev_gem_full; the branch's Silver SQL applied in DuckDB to the scratch Bronze (and once more with the
production Bronze's first-build entities added, to check the fallback); the Silver test; Silver written as a scratch
Iceberg table and warehouse/observations.py run on it twice (--trial, the branch's Gold SQL, production
gold.map_geography read-only); the curated build stage rendered on the new Silver and compared with production
gold.build_world_bank_gem. Reads production Bronze/Gold read-only; everything written is removed (finally).
At most 10 annotations; library annotations are printed. Deleted before merge.

python -m dev.gem_full_trial
"""

from __future__ import annotations

import contextlib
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

from ingestion.common import bronze_files as bf
from ingestion.common import bulk_bronze, report
from ingestion.common.r2 import catalog, req, s3

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = "zz_dev_gem_full"
LAND = f"{SCRATCH}/01_landing"
ANNOTATE = report.annotate
CAPTURED: list[tuple[str, str, object]] = []


def quiet(level, title, data) -> None:
    CAPTURED.append((level, title, data))
    print(f"[{level}] {title}: {data}", flush=True)


report.annotate = bulk_bronze.annotate = quiet
from ingestion.to_bronze.world_bank_gem import load as bronze  # noqa: E402
from ingestion.to_landing.world_bank_gem import extract  # noqa: E402
from warehouse import observations as obs  # noqa: E402

extract.annotate = quiet
obs.annotate = quiet
GROUPS = ("N-P", "W-Z")  # third run: Poland's group and the World; the full load is proven by runs 46405818062, 46413995141
_groups = extract.groups
extract.groups = lambda countries: {k: v for k, v in _groups(countries).items() if k in GROUPS}

MACROS = "\n".join(
    (ROOT / f).read_text() for f in ("warehouse/macros/sources/world_bank_gem.sql", "warehouse/macros/m49.sql")
)


def render(path: Path, tables: dict[str, str]) -> str:
    text = MACROS + re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def one(con, sql):
    return con.sql(sql).fetchall()[0]


def rows(con, sql, limit=40):
    return [tuple(str(v)[:80] if isinstance(v, str) else v for v in r) for r in con.sql(sql).fetchall()[:limit]]


def cleanup(cat, client) -> dict:
    removed = 0
    for bucket in (req("STORAGE_LANDING_BUCKET_NAME"), req("STORAGE_LAKEHOUSE_BUCKET_NAME")):
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{SCRATCH}/"):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
                removed += len(keys)
    dropped, errors = [], []
    for _ in range(3):
        listed = list(cat.list_tables(SCRATCH)) if (SCRATCH,) in cat.list_namespaces() else []
        if not listed:
            break
        for ident in listed:
            try:
                cat.drop_table(ident)
                dropped.append(ident[-1])
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{ident[-1]}: {type(exc).__name__}")
        time.sleep(5)
    with contextlib.suppress(Exception):
        cat.drop_namespace(SCRATCH)
    left = sum(
        len(p.get("Contents", []))
        for b in (req("STORAGE_LANDING_BUCKET_NAME"), req("STORAGE_LAKEHOUSE_BUCKET_NAME"))
        for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/")
    )
    return {
        "objects_removed": removed,
        "tables_dropped": len(dropped),
        "errors": errors[:5],
        "objects_left": left,
        "namespace_left": (SCRATCH,) in cat.list_namespaces(),
    }


SILVER_COLUMNS = [
    ("entity", "VARCHAR"),
    ("series_code", "VARCHAR"),
    ("series_name", "VARCHAR"),
    ("country_code", "VARCHAR"),
    ("country_name", "VARCHAR"),
    ("time_code", "VARCHAR"),
    ("frequency", "VARCHAR"),
    ("period_start", "DATE"),
    ("value", "DOUBLE"),
    ("raw_sha256", "VARCHAR"),
    ("source_version", "VARCHAR"),
    ("ingested_at", "TIMESTAMPTZ"),
    ("source_row_number", "BIGINT"),
]


def write_silver(con, cat, client) -> dict:
    """The DuckDB Silver as a scratch Iceberg table, one file per entity (identity partition on entity)."""
    table_id = (SCRATCH, "silver_gem_observations")
    bf.ensure_table(cat, table_id, SILVER_COLUMNS, "entity")
    lake = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    schema = pa.schema(
        [
            (n, {"VARCHAR": pa.string(), "DATE": pa.date32(), "DOUBLE": pa.float64(), "BIGINT": pa.int64()}.get(
                k, pa.timestamp("us", tz="UTC")
            ))
            for n, k in SILVER_COLUMNS
        ]
    )
    uris = []
    with tempfile.TemporaryDirectory() as tmp:
        for (entity,) in con.sql("select distinct entity from silver order by 1").fetchall():
            data = con.sql(
                "select " + ", ".join(n for n, _ in SILVER_COLUMNS) + f" from silver where entity = '{entity}'"
            ).to_arrow_table().cast(schema)
            path = Path(tmp) / f"{entity}.parquet"
            pq.write_table(data, path, compression="zstd")
            uris.append(bf.upload(client, lake, f"{SCRATCH}/silver/gem_observations/{entity}.parquet", path, entity))
    bf.commit(cat, table_id, uris, ["entity"], "gem-trial-silver")
    return {"files": len(uris)}


def obs_run(*extra) -> list:
    started = time.monotonic()
    out = obs.run(["--source", "world_bank_gem", "--trial", SCRATCH, "--minutes", "60", *extra])
    brief = [out["result"], out.get("built", 0), out.get("rows", 0), out.get("rejected", 0), out.get("failed", 0)]
    if out.get("rejected_blocks") or out.get("failed_blocks"):
        brief.append({"rejected": out.get("rejected_blocks"), "failed": out.get("failed_blocks")})
    brief.append(round(time.monotonic() - started))
    return brief


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "])"


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = bf.retry(catalog, "catalog"), s3()
    landing_bucket = req("STORAGE_LANDING_BUCKET_NAME")
    before = cleanup(cat, client)
    con = duckdb.connect()
    con.execute("SET memory_limit = '10GB'; SET preserve_insertion_order = false")
    try:
        # Landing, twice, then inspect and verify
        land: dict = {"cleanup_before": before}
        for attempt in (1, 2):
            t0 = time.monotonic()
            code = extract.main(["--mode", "load", "--landing-root", LAND, "--budget-minutes", "240"])
            summary = [d for _, t, d in CAPTURED if t == "world_bank_gem landing load"][-1]
            land[f"load_{attempt}"] = {
                "exit": code,
                "seconds": round(time.monotonic() - t0),
                **{
                    k: summary.get(k)
                    for k in (
                        "economies",
                        "entities",
                        "missing",
                        "stale",
                        "current",
                        "landed_new",
                        "landed_changed",
                        "unchanged",
                        "no_values",
                        "not_started_time_budget",
                        "failed_count",
                        "failed_entities",
                        "series_not_declared",
                        "source_version",
                    )
                    if summary.get(k) not in (None, 0, [])
                },
            }
        land["inspect_exit"] = extract.main(["--mode", "inspect", "--landing-root", LAND])
        land["verify_exit"] = extract.main(["--mode", "verify", "--landing-root", LAND])
        held = extract.landed(client, landing_bucket, LAND)
        sizes = [r["size_bytes"] for v in held.values() for r in v]
        land["landed_files_mb_max_mb"] = [len(sizes), round(sum(sizes) / 1e6, 1), round(max(sizes) / 1e6, 2)]
        land["groups"] = {
            r["country_group"]: len(r["countries"]) for v in held.values() for r in v if r["series_id"] == "CPTOTSAXN"
        }

        # Bronze, twice
        for attempt in (1, 2):
            t0 = time.monotonic()
            bronze.load(60, landing_root=LAND, namespace=SCRATCH)
            run = [d for _, t, d in CAPTURED if t.endswith("Bronze from Landing")][-1]
            land[f"bronze_{attempt}"] = [
                run["appended_files"],
                run["rows_added"],
                run["rejected"],
                round(time.monotonic() - t0),
            ]
        ANNOTATE("notice", "gem trial: landing and bronze", land)

        b = cat.load_table((SCRATCH, "gem_observations")).scan().to_arrow()
        con.register("bronze_arrow", b)
        con.execute("create table bronze as select * from bronze_arrow")
        con.unregister("bronze_arrow")
        silver_sql = render(ROOT / "warehouse/models/silver/world_bank_gem/gem_observations.sql", {"gem_observations": "bronze"})
        con.execute("create table silver as " + silver_sql)
        s = {
            "bronze_rows": one(con, "select count(*) from bronze")[0],
            "silver_rows": one(con, "select count(*) from silver")[0],
            "dup_grain": one(
                con,
                "select count(*) from (select 1 from silver group by series_code, country_code, time_code having count(*) > 1)",
            )[0],
            "null_keys": one(
                con,
                "select count(*) from silver where series_code is null or country_code is null or time_code is null "
                "or frequency is null or period_start is null or raw_sha256 is null",
            )[0],
            "series_economies_entities": one(
                con, "select count(distinct series_code), count(distinct country_code), count(distinct entity) from silver"
            ),
            "frequency": rows(con, "select frequency, count(*), min(time_code), max(time_code) from silver group by 1 order by 1"),
            "zero_nan_null": one(
                con,
                "select count(*) filter (where value = 0), count(*) filter (where isnan(value)), "
                "count(*) filter (where value is null) from silver",
            ),
            "versions": rows(con, "select source_version, count(*) from silver group by 1"),
            "per_series": rows(
                con,
                "select series_code, count(*), count(distinct country_code), string_agg(distinct frequency, '') "
                "from silver group by 1 order by 1",
            ),
        }
        ANNOTATE("notice", "gem trial: silver", s)

        # Fallback: production Bronze (first-build entities series_<id>, EU27) added to the scratch Bronze
        fb: dict = {}
        try:
            prod = cat.load_table(("bronze", "gem_observations")).scan().to_arrow()
            con.register("prod_arrow", prod)
            con.execute("create table bronze_prod as select * from prod_arrow")
            con.unregister("prod_arrow")
            fb["prod_bronze_rows_entities"] = one(con, "select count(*), count(distinct entity) from bronze_prod")
            con.execute("create view bronze_both as select * from bronze union all by name select * from bronze_prod")
            both = render(ROOT / "warehouse/models/silver/world_bank_gem/gem_observations.sql", {"gem_observations": "bronze_both"})
            fb["silver_with_old_rows"] = one(con, f"select count(*) from ({both})")[0]
            fb["rows_differing_from_scratch_only"] = one(
                con,
                f"select count(*) from ((select series_code, country_code, time_code, value, raw_sha256 from ({both})) "
                "except (select series_code, country_code, time_code, value, raw_sha256 from silver))",
            )[0]
            con.execute(
                "create view bronze_partial as select * from bronze where entity not like '%countries_N-P' "
                "union all by name select * from bronze_prod"
            )
            part = render(ROOT / "warehouse/models/silver/world_bank_gem/gem_observations.sql", {"gem_observations": "bronze_partial"})
            fb["partial_np_POL_rows_entities_vs_old_rows"] = [
                *one(con, f"select count(*), count(distinct entity) from ({part}) where country_code = 'POL'"),
                one(
                    con,
                    "select count(*) from (select * from bronze_prod where country_code = 'POL' "
                    "qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1)",
                )[0],
            ]
            fb["prod_vs_new_POL_cpi_yoy_values_differ"] = one(
                con,
                "select count(*) from (select * from bronze_prod where country_code = 'POL' "
                "qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1) p "
                "join silver n on n.series_code = p.series_code and n.country_code = 'POL' and n.time_code = p.time_code "
                "where p.value_text <> cast(n.value as varchar) and cast(p.value_text as double) <> n.value",
            )[0]
            con.execute("drop table bronze_prod")
        except Exception:  # noqa: BLE001
            fb["error"] = traceback.format_exc()[-1500:]

        # The Silver test
        test = render(ROOT / "warehouse/tests/world_bank_gem_series.sql", {"gem_observations": "silver"})
        fb["test_world_bank_gem_series_failing"] = rows(con, test)
        ANNOTATE("notice", "gem trial: fallback and test", fb)

        # Gold by rule: observations.py on a scratch Silver table
        g: dict = {"silver_table": write_silver(con, cat, client)}
        obs.SOURCES["world_bank_gem"]["tables"] = {
            "gem_observations": ((SCRATCH, "silver_gem_observations"), "gold_world_bank_gem_build")
        }
        g["run_load"] = obs_run()
        g["run_again"] = obs_run()
        state = {
            name: bf.retry(lambda t=t: cat.load_table(t), name)
            for name, t in obs.table_ids("world_bank_gem", SCRATCH).items()
        }
        from ingestion.common import entity_tables as et

        con.execute("INSTALL httpfs; LOAD httpfs")
        endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
        con.execute(
            "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
            [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
        )
        for name, short in (("observations", "o"), ("series", "ser"), ("measures", "m"), ("geography", "geo")):
            held_files = et.state(state[name], obs.ENTITY)
            paths = [p for h in held_files.values() for p in h["paths"]]
            con.execute(f"create or replace view {short} as select * from {files(paths)}")
        g.update(
            {
                "rows": one(con, "select count(*) from o")[0],
                "dup_series_x_date": one(
                    con, "select count(*) from (select 1 from o group by series_key, date_key having count(*) > 1)"
                )[0],
                "null_keys": one(
                    con,
                    "select count(*) from o where series_key is null or measure_key is null or geography_key is null "
                    "or date_key is null or frequency is null or value is null",
                )[0],
                "series_measures": one(con, "select (select count(*) from ser), (select count(*) from m)"),
                "measures_two_freq": one(con, "select count(*) from (select measure_key from o group by 1 having count(distinct frequency) > 1)")[0],
                "freq": rows(con, "select frequency, count(*), min(date_key)::varchar, max(date_key)::varchar from o group by 1 order by 1"),
                "units": rows(con, "select unit_key, count(*), sum(points) from m group by 1 order by 3 desc"),
                "areas_matched_unmatched_pts": one(
                    con,
                    "select count(*) filter (where geography_key <> '_X'), count(*) filter (where geography_key = '_X'), "
                    "coalesce(sum(points) filter (where geography_key = '_X'), 0) from geo",
                ),
                "unmatched_codes": [r[0] for r in con.sql("select geography_source_code from geo where geography_key = '_X' order by 1").fetchall()],
                "silver_rows_not_loaded": one(
                    con, "select (select count(*) from silver where value is not null) - (select count(*) from o)"
                )[0],
            }
        )
        ANNOTATE("notice", "gem trial: gold by rule", g)

        # Curated stage on the new Silver vs production gold.build_world_bank_gem
        c: dict = {}
        con.register("dimg", cat.load_table(("gold", "dim_geography")).scan().to_arrow())
        geo_macro = re.search(r"macro poc_geography__world_bank_gem\(\) %\}(.*?)\{% endmacro", MACROS, re.S).group(1)
        con.execute(f"create table map_geography as with geo as (select * from dimg), {geo_macro} select * from world_bank_gem")
        c["map_rows_wlt"] = one(con, "select count(*), count(*) filter (where source_code = 'WLT') from map_geography")
        cur = render(ROOT / "warehouse/models/gold/poc_build_world_bank_gem.sql", {"poc_map_geography": "map_geography", "gem_observations": "silver"})
        con.execute("create table cur as " + cur)
        con.register("prodb_all", cat.load_table(("gold", "build_world_bank_gem")).scan().to_arrow())
        con.execute(
            "create table prodb as select * from prodb_all where geography_source_code in "
            "(select distinct country_code from silver)"
        )
        c["rows_new_prod"] = one(con, "select (select count(*) from cur), (select count(*) from prodb)")
        c["block_ids_new_prod"] = one(con, "select (select string_agg(distinct block_id, ',' order by block_id) from cur) = (select string_agg(distinct block_id, ',' order by block_id) from prodb), (select count(distinct block_id) from cur)")
        c["dup_series_x_date"] = one(con, "select count(*) from (select 1 from cur group by measure_key, geography_key, breakdown_json, date_key having count(*) > 1)")[0]
        c["prod_rows_missing_in_new"] = one(con, "select count(*) from (select measure_key, geography_key, date_key from prodb except select measure_key, geography_key, date_key from cur)")[0]
        c["new_rows_not_in_prod"] = one(con, "select count(*) from (select measure_key, geography_key, date_key from cur except select measure_key, geography_key, date_key from prodb)")[0]
        c["values_differ"] = one(con, "select count(*) from cur join prodb using (measure_key, geography_key, date_key) where cur.value <> prodb.value")[0]
        c["differ_sample"] = rows(con, "select measure_key, geography_key, date_key::varchar, prodb.value, cur.value from cur join prodb using (measure_key, geography_key, date_key) where cur.value <> prodb.value limit 8")
        c["versions_new_prod"] = one(con, "select (select max(source_version) from cur), (select max(source_version) from prodb)")
        ANNOTATE("notice", "gem trial: curated stage vs production", c)

        p = {
            "newest_by_measure_PL": rows(
                con,
                "select o.measure_key, o.date_key::varchar, o.value from o where o.geography_key = 'PL' "
                "qualify row_number() over (partition by o.series_key order by o.date_key desc) = 1 order by 1",
                limit=80,
            ),
            "pl_2024_annual": rows(con, "select measure_key, value from o where geography_key = 'PL' and date_key = '2024-01-01' and frequency = 'A' order by 1", limit=40),
        }
        try:
            import requests

            meta = {}
            for sid in ("TOTRESV", "DSTKMKTXD", "DMGSRMRCHSAXD", "NEER"):
                r = requests.get(
                    f"https://api.worldbank.org/v2/sources/15/series/{sid}/metadata?format=json",
                    headers={"User-Agent": extract.USER_AGENT},
                    timeout=60,
                )
                meta[sid] = r.text[:400]
                time.sleep(2)
            p["metadata"] = meta
        except Exception as exc:  # noqa: BLE001
            p["metadata_error"] = str(exc)[:200]
        ANNOTATE("notice", "gem trial: Poland", p)
    except Exception:  # noqa: BLE001
        ANNOTATE("error", "gem trial failed", {"traceback": traceback.format_exc()[-3000:]})
    finally:
        ANNOTATE("notice", "gem trial: cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
