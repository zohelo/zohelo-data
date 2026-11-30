"""Dev trial of ceidg (#3049) on the branch's code: Landing and Bronze into zz_dev_3049/ (both buckets) and namespace
zz_dev_3049, each twice (the second Landing run must send no request: one copy a day); Bronze profiled; the branch's
Silver SQL and its tests (yml tests, the completeness test, the Bronze-to-Silver test); the geography macro rendered
against production gold.dim_geography (read only); the Gold build stage with its tests, the grain check by
series_key x date_key and the values for Poland; the source/licence/unit rows. No entry content is printed or
written. Everything written is removed at the end (finally). Never merged."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import sys
import time

import duckdb
import jinja2
import yaml

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from ingestion.to_bronze.ceidg import load as bronze
from ingestion.to_landing.ceidg import extract

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "ceidg"
SCRATCH = "zz_dev_3049"
LAND = f"{SCRATCH}/01_landing"
SM, GM = "ceidg_entry_counts", "poc_build_ceidg"


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def landed_state(client, bucket) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def yml_tests(con, n, path: Path) -> dict[str, int]:
    failures = {}
    for model in yaml.safe_load(path.read_text())["models"]:
        name = model["name"]
        for test in model.get("tests", []):
            if "unique" in test:
                expr = test["unique"]["column_name"]
                failures[f"{name} unique"] = n(f"select count(*) from (select 1 from {name} group by {expr} having count(*) > 1)")
        for column in model.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"{name} accepted_values {c}"] = n(
                        f"select count(*) from {name} where {c} is not null and cast({c} as varchar) not in (select v from allowed)"
                    )
    return failures


def run_test(con, path: Path, tables: dict[str, str]) -> list:
    return con.sql(f"select * from ({render(path, tables)}) limit 5").fetchall()


def main(argv) -> int:
    client = s3()
    land_bucket = req("STORAGE_LANDING_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    os.environ["GITHUB_ACTIONS"] = "true"
    started = time.monotonic()
    try:
        states, codes, seconds = [], [], []
        for attempt in (1, 2):
            print(f"\n##### landing extract {attempt}", flush=True)
            t0 = time.monotonic()
            codes.append(quiet(extract.main, ["--mode", "load", "--budget-minutes", "60", "--landing-root", LAND]))
            seconds.append(round(time.monotonic() - t0))
            states.append(landed_state(client, land_bucket))
        inspect_rc = quiet(extract.main, ["--mode", "inspect", "--landing-root", LAND])
        verify_rc = quiet(extract.main, ["--mode", "verify", "--landing-root", LAND])
        receipts = extract.landed(client, land_bucket, LAND)
        landing_stats = {
            "files": len([k for k, _ in states[0] if not k.endswith(".receipt.json")]),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes, "seconds": seconds, "inspect_exit": inspect_rc, "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "detail": receipts[-1]["detail"] if receipts else None,
        }
        annotate("notice" if not any(codes) and receipts else "error", "ceidg trial landing", landing_stats)
        if not receipts:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(bronze.load, 30, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, bronze.TABLE)).current_snapshot()
            snapshots.append(snap.snapshot_id if snap else None)
        rows = cat.load_table((SCRATCH, bronze.TABLE)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, bronze.REJECTED)).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con.register("b", rows)
        bronze_stats = {
            "rows": rows.num_rows,
            "files": n("select count(distinct raw_sha256) from b"),
            "http": n("select string_agg(http_status || '=' || c, ' ') from (select http_status, count(*) c from b group by 1)"),
            "null_counts": n("select count(*) from b where entry_count is null"),
            "dup_keys": n("select count(*) from (select 1 from b group by raw_sha256, area_code, status_code having count(*) > 1)"),
            "rejected": [(x.get("entity"), (x.get("error") or x.get("reason") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected else "error", "ceidg trial bronze", bronze_stats)

        sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {bronze.TABLE: "b"})
        con.sql(f"create table {SM} as " + sql)
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = run_test(con, ROOT / f"warehouse/tests/{SM}_complete.sql", {SM: SM})
        failures[f"{SM} complete"] = len(found)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_snapshots_in_silver.sql", {bronze.TABLE: "b", SM: SM})
        failures["snapshots_in_silver"] = len(missing)
        silver_stats = {
            "rows": n(f"select count(*) from {SM}"),
            "snapshots": n(f"select string_agg(distinct cast(snapshot_date as varchar), ',') from {SM}"),
            "answer_status": n(f"select string_agg(answer_status || '=' || c, ' ') from (select answer_status, count(*) c from {SM} group by 1)"),
            "areas": n(f"select count(distinct area_code) from {SM}"),
            "smallest_area_total": n(f"select min(entries) from {SM} where status_code = '_T' and area_code <> 'PL'"),
            "voiv_sum_vs_pl_T": n(f"select (select entries from {SM} where area_code = 'PL' and status_code = '_T') - sum(entries) from {SM} where area_code <> 'PL' and status_code = '_T'"),
            "complete_fail": [list(map(str, r)) for r in found[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "ceidg trial silver", silver_stats)

        # geography: the branch's macro against production gold.dim_geography (read only)
        con.register("geo", cat.load_table(("gold", "dim_geography")).scan().to_arrow())
        macro = (ROOT / "warehouse/macros/sources/ceidg.sql").read_text()
        body = macro.split("{% macro poc_geography__ceidg() %}")[1].split("{% endmacro %}")[0]
        con.sql(f"create table map as with {body} select source_system, source_code, geography_key from ceidg")
        con.sql("create table poc_map_geography as select * from map")
        geo_stats = {
            "codes": n("select count(*) from map"),
            "dup_codes": n("select count(*) from (select source_code from map group by 1 having count(*) > 1)"),
            "silver_codes_unmapped": n(f"select string_agg(distinct area_code, ',') from {SM} where area_code not in (select source_code from map)"),
            "sample": n("select string_agg(source_code || '=' || geography_key, ' ' order by source_code) from map"),
        }
        annotate("notice" if not geo_stats["dup_codes"] and not geo_stats["silver_codes_unmapped"] else "error", "ceidg trial geography", geo_stats)

        con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", {SM: SM, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "measures": n(f"select count(distinct measure_key) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c from {GM} group by 1)"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "zero_values": n(f"select count(*) from {GM} where value = 0"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"] or gold_stats["unmatched_geography"]
        annotate("error" if bad else "notice", "ceidg trial gold", gold_stats)
        annotate("notice", "ceidg trial values (Poland, mazowieckie, lubuskie)", {
            r[0]: r[1] for r in con.sql(f"""select geography_key, string_agg(measure_codes || '=' || cast(value as bigint), ' ' order by measure_codes)
                from {GM} where geography_source_code in ('PL', '14', '08') group by 1""").fetchall()})
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        annotate("notice", "ceidg trial catalogue and licence", {
            "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
            "licence_row": lic.get(src[0]["licence_key"], "MISSING"),
            "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
            "seconds_total": round(time.monotonic() - started)})
    finally:
        removed = 0
        for bucket in (land_bucket, req("STORAGE_LAKEHOUSE_BUCKET_NAME")):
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
            print("drop failed", exc)
        left = sum(len(p.get("Contents", [])) for b in (land_bucket, req("STORAGE_LAKEHOUSE_BUCKET_NAME"))
                   for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/"))
        annotate("notice", "ceidg trial cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
