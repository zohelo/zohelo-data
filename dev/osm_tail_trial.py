"""Dev trial of the osm_poland Gold long-tail threshold (follow-up of the #3266 review; test branch only, never merged).

The full osm_poland trial of #3262 (same steps), plus the long-tail figures of Gold.

Landing (the newest osm-poland-* release of this repository, 16 extracts, reduced to tag counts) into
zz_dev_3262/01_landing twice (the second must download nothing) plus inspect and verify; Bronze into namespace
zz_dev_3262 twice; the Silver SQL with its tests; the geography macro against production gold.dim_geography (read
only); the Gold build stage with its tests, the grain by series_key x date_key and spot values. Everything written is
removed in `finally`. Argument `local`: a synthetic document, no R2 and no download.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import time

import duckdb
import jinja2
import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "osm_poland"
SCRATCH = "zz_dev_osm_tail"
LAND = f"{SCRATCH}/01_landing"
SM, GM = "osm_poland_tag_counts", "poc_build_osm_poland"


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def yml_tests(con, path: Path) -> dict[str, int]:
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    failures = {}
    for model in yaml.safe_load(path.read_text())["models"]:
        name = model["name"]
        for test in model.get("tests", []):
            if "unique" in test:
                failures[f"{name} unique"] = n(f"select count(*) from (select 1 from {name} group by {test['unique']['column_name']} having count(*) > 1)")
        for column in model.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"{name} accepted_values {c}"] = n(f"select count(*) from {name} where {c} is not null and cast({c} as varchar) not in (select v from allowed)")
    return failures


def warehouse(con, geo_rows, out) -> None:
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    con.sql(f"create or replace table {SM} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {SM: "b"}))
    fails = yml_tests(con, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
    found = con.sql(f"select * from ({render(ROOT / 'warehouse/tests/osm_poland_entities_in_silver.sql', {SM: SM})})").fetchall()
    fails["osm_poland_entities_in_silver"] = len(found)
    out("silver", {
        "rows": n(f"select count(*) from {SM}"), "voivodeships": n(f"select count(distinct voivodeship) from {SM}"),
        "extract_dates": n(f"select string_agg(distinct cast(extract_date as varchar), ',') from {SM}"),
        "rows_by_kind": n(f"select string_agg(kind || '=' || c, ' ') from (select kind, count(*) c from {SM} group by 1 order by 1)"),
        "values_per_key_max": n(f"select max(c) from (select tag_key, count(distinct tag_value) c from {SM} group by 1)"),
        "values_per_key": n(f"select string_agg(tag_key || '=' || c, ' ' order by tag_key) from (select tag_key, count(distinct tag_value) c from {SM} group by 1)"),
        "missing_found": [list(map(str, r)) for r in found[:3]],
        "test_failures": {k: v for k, v in fails.items() if v} or "none", "tests_run": len(fails),
    })
    con.sql("create or replace table geo as select * from geo_rows")
    macro = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()
    body = macro.split("{% macro poc_geography__osm_poland() %}")[1].split("{% endmacro %}")[0]
    body = "\n".join(line for line in body.splitlines() if not line.strip().startswith("--"))
    con.sql(f"create or replace table poc_map_geography as with {body} select source_system, source_code, geography_key from osm_poland")
    out("geography", {
        "codes": n("select count(*) from poc_map_geography"),
        "silver_codes_unmapped": n(f"select string_agg(distinct terc, ',') from {SM} where terc not in (select source_code from poc_map_geography)"),
        "sample": n("select string_agg(source_code || '=' || geography_key, ' ' order by source_code) from poc_map_geography"),
    })
    con.sql(f"create or replace table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", {SM: SM, "poc_map_geography": "poc_map_geography"}))
    gfails = yml_tests(con, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
    series = "measure_key || '|' || geography_key || '|' || breakdown_json"
    out("gold", {
        "rows": n(f"select count(*) from {GM}"), "measures": n(f"select count(distinct measure_key) from {GM}"),
        "blocks": n(f"select count(distinct block_id) from {GM}"),
        "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
        "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c from {GM} group by 1)"),
        "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
        "zero_or_null": n(f"select count(*) from {GM} where value is null or value <= 0"),
        "date_keys": n(f"select string_agg(distinct cast(date_key as varchar), ',') from {GM}"),
        "test_failures": {k: v for k, v in gfails.items() if v} or "none", "tests_run": len(gfails),
    })
    tail = {}
    for k in (1, 10, 50, 100, 500):
        tail[f"values_kept_at_{k}"] = n(f"select count(*) from (select 1 from {SM} group by extract_date, kind, tag_key, tag_value having sum(objects) >= {k})")
    out("long tail", {
        **tail,
        "silver_value_rows": n(f"select count(*) from {SM}"),
        "gold_value_rows": n(f"select count(*) from {GM} where not is_total"),
        "gold_total_rows": n(f"select count(*) from {GM} where is_total"),
        "gold_series": n(f"select count(distinct {series}) from {GM}"),
        "values_per_key_gold": n(f"select string_agg(block_id || '=' || c, ' ' order by block_id) from (select block_id, count(distinct breakdown_json) - 1 c from {GM} group by 1)"),
        "totals_equal_silver_sum": n(f"""select count(*) = 0 from (select terc, kind, tag_key, extract_date, sum(objects) s from {SM} group by all) s
            full join (select geography_source_code terc, measure_codes kind, block_id tag_key, date_key extract_date, value from {GM} where is_total) g
            using (terc, kind, tag_key, extract_date) where s.s is distinct from g.value"""),
        "value_rows_over_total": n(f"""select count(*) from (select measure_key, geography_key, date_key, sum(value) filter (where not is_total) v,
            max(value) filter (where is_total) t from {GM} group by all) where v > t"""),
        "share_of_objects_in_value_rows_min": n(f"""select round(min(v / t), 4) from (select measure_key, geography_key, date_key,
            sum(value) filter (where not is_total) v, max(value) filter (where is_total) t from {GM} group by all) where v is not null"""),
        "shop_node_values_sample_dropped": n(f"""select string_agg(tag_value, ' | ') from (select tag_value from {SM} where tag_key = 'shop' and kind = 'node'
            group by 1 having sum(objects) < 100 order by sum(objects) desc limit 8)"""),
    })
    out("values (mazowieckie TERC 14, opolskie 16)", {
        r[0]: r[1] for r in con.sql(f"""select geography_source_code, string_agg(measure_key || '=' || cast(value as bigint), ' ' order by measure_key)
            from {GM} where is_total and geography_source_code in ('14', '16') and measure_key in (
            'osm_poland:amenity:osm_objects:node', 'osm_poland:building:osm_objects:way', 'osm_poland:shop:osm_objects:node',
            'osm_poland:highway:osm_objects:way') group by 1""").fetchall()})
    out("values by tag (mazowieckie)", {
        r[0]: r[1] for r in con.sql(f"""select measure_key || ' ' || breakdown_json, cast(value as bigint) from {GM} where geography_source_code = '14'
            and breakdown_json in ('{{"value":"pharmacy"}}', '{{"value":"charging_station"}}', '{{"value":"school"}}', '{{"value":"supermarket"}}')
            and measure_key like '%:node' order by 1""").fetchall()})


def local() -> int:
    from ingestion.to_bronze.osm_poland import load as bronze
    from ingestion.to_landing.osm_poland import extract

    con = duckdb.connect()
    tables = []
    for name, terc in list(extract.VOIVODESHIPS.items()):
        release = {"tag": "osm-poland-2026-11", "assets": {name: {"name": f"{name}-261129.osm.pbf", "date": "261129"}}}
        body = extract.document(name, release, {"totals": {"node": 10, "way": 5}, "rows": [["node", "amenity", "school", 3], ["way", "amenity", "school", 1], ["node", "shop", "bakery", 2]]})
        receipt = {"entity": extract.entity(name), "sha256": terc * 32, "version_token": "20261129T000000Z", "ingested_at": "20261130T120000Z"}
        tables.append(bronze.decode(body, receipt))
    import pyarrow as pa

    con.register("b", pa.concat_tables(tables))
    con.sql("create table geo_rows as select '14' as terc_code, 'TERC:1400000' as geography_key, 'wojewodztwo' as level_name")
    warehouse(con, None, lambda t, d: print(t, json.dumps(d, default=str)))
    return 0


def main(argv) -> int:
    if argv[:1] == ["local"]:
        return local()
    from ingestion.common import bronze_files as bf
    from ingestion.common.r2 import catalog, req, s3
    from ingestion.common.report import annotate
    from ingestion.to_bronze.osm_poland import load as bronze
    from ingestion.to_landing.osm_poland import extract
    from ingestion.to_landing.patterns import bulk_file

    def out(title, data, level="notice"):
        bad = isinstance(data, dict) and data.get("test_failures") not in (None, "none")
        os.environ["GITHUB_ACTIONS"] = "true"
        annotate("error" if bad else level, f"osm tail {title}", data)
        os.environ["GITHUB_ACTIONS"] = "false"

    client, land_bucket, lake_bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME"), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    os.environ["GITHUB_ACTIONS"] = "false"
    started = time.monotonic()

    def keys():
        return sorted((o["Key"], o["Size"]) for p in client.get_paginator("list_objects_v2").paginate(Bucket=land_bucket, Prefix=f"{SCRATCH}/") for o in p.get("Contents", []))

    try:
        codes, states, seconds = [], [], []
        for _ in (1, 2):
            t0 = time.monotonic()
            codes.append(extract.main(["--mode", "load", "--landing-root", LAND]))
            seconds.append(round(time.monotonic() - t0))
            states.append(keys())
        inspect_rc = extract.main(["--mode", "inspect", "--landing-root", LAND])
        verify_rc = extract.main(["--mode", "verify", "--landing-root", LAND])
        receipts = [r for s in extract.specs() for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, s["entity"], LAND))]
        files = [(k, s) for k, s in states[0] if not k.endswith(".receipt.json")]
        out("landing", {
            "exit_codes": codes, "seconds": seconds, "inspect_exit": inspect_rc, "verify_exit": verify_rc,
            "receipts": len(receipts), "files": len(files), "bytes": sum(s for _, s in files),
            "largest_bytes": max((s for _, s in files), default=0), "second_run_wrote_nothing": states[0] == states[1],
            "versions": sorted({r["version_token"] for r in receipts}), "detail_keys": sorted((receipts[0].get("detail") or {}) if receipts else []),
            "asset_bytes": sum((r.get("detail") or {}).get("asset_size", 0) for r in receipts),
        }, "notice" if not any(codes) and len(receipts) == 16 else "error")
        if not receipts:
            return 1
        snaps = []
        for _ in (1, 2):
            bronze.load(landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, bronze.TABLE)).current_snapshot()
            snaps.append(snap.snapshot_id if snap else None)
        rows = cat.load_table((SCRATCH, bronze.TABLE)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con = duckdb.connect()
        con.register("b", rows)
        n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
        out("bronze", {
            "rows": rows.num_rows, "files": n("select count(distinct raw_sha256) from b"), "entities": n("select count(distinct entity) from b"),
            "objects_read": n("select string_agg(kind || '=' || s, ' ') from (select kind, sum(distinct objects_read_kind::bigint) s from (select distinct entity, kind, objects_read_kind from b) group by 1 order by 1)"),
            "second_load_appended_nothing": snaps[0] == snaps[1],
            "rejected": [(x.get("entity"), str(x.get("error") or x.get("reason") or "")[:200]) for x in rejected],
        }, "notice" if not rejected else "error")
        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo_rows", geo)
        warehouse(con, geo, out)
        out("timing", {"seconds": round(time.monotonic() - started)})
    finally:
        removed = 0
        for bucket in (land_bucket, lake_bucket):
            for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{SCRATCH}/"):
                for obj in page.get("Contents", []):
                    client.delete_object(Bucket=bucket, Key=obj["Key"])
                    removed += 1
        dropped = []
        try:
            for ident in cat.list_tables(SCRATCH):
                cat.drop_table(ident)
                dropped.append(ident[-1])
            cat.drop_namespace(SCRATCH)
        except Exception as exc:  # noqa: BLE001
            print("drop failed", type(exc).__name__)
        left = sum(len(p.get("Contents", [])) for b in (land_bucket, lake_bucket) for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/"))
        os.environ["GITHUB_ACTIONS"] = "true"
        annotate("notice" if not left else "error", "osm tail cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
