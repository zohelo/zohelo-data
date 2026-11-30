"""Dev trial of nbp_monetary (#3398, #3399) on the branch's code: Landing and Bronze into zz_dev_3398/ (both buckets)
and namespace zz_dev_3398, each twice; Bronze profiled; the branch's Silver SQL and its tests (yml tests, the
completeness test, the Bronze-to-Silver test); then, when the build model exists, the Gold build stage with its
tests, the grain check by series_key x date_key, the selected-items test and spot values for Poland, and the
source/licence/unit rows. Everything written is removed at the end (finally). Never merged."""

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
from ingestion.to_bronze.nbp_monetary import load as bronze
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "nbp_monetary"
SCRATCH = "zz_dev_3398"
LAND = f"{SCRATCH}/01_landing"
SM, GM = "nbp_monetary_series", "poc_build_nbp_monetary"
MACROS = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text()
LABEL_SHEETS = ["AM", "MIF_N_GD", "MIF_Z_GD", "MIF_N_P", "MIF_Z_P"]


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = MACROS + re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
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
        states, codes = [], []
        for attempt in (1, 2):
            print(f"\n##### landing extract {attempt}", flush=True)
            codes.append(quiet(bulk_file.main, SOURCE, "load", landing_root=LAND))
            states.append(landed_state(client, land_bucket))
            if attempt == 1:
                time.sleep(10)
        inspect_rc = quiet(bulk_file.main, SOURCE, "inspect", landing_root=LAND)
        verify_rc = quiet(bulk_file.main, SOURCE, "verify", landing_root=LAND)
        receipts = [r for s in bulk_file.declaration(SOURCE)
                    for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, s["entity"], LAND))]
        landing_stats = {
            "files": len([k for k, _ in states[0] if not k.endswith(".receipt.json")]),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes, "inspect_exit": inspect_rc, "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "versions": {r["entity"]: r["version_token"] for r in receipts},
            "version_basis": sorted({r["version_basis"] for r in receipts}),
        }
        annotate("notice" if not any(codes) and receipts else "error", "nbp_monetary trial landing", landing_stats)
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
            "per_entity": n("select string_agg(entity || '=' || c || '/' || s, ' ' order by entity) from (select entity, count(*) c, count(distinct sheet_name) s from b group by 1)"),
            "merge_rows": n("select count(*) from b where cell_type = 'merge'"),
            "dup_cells": n("select count(*) from (select 1 from b where cell_type <> 'merge' group by raw_sha256, sheet_name, row_number, column_number having count(*) > 1)"),
            "text_in_data": n("select string_agg(v || '=' || c, ' ') from (select trim(value_text) v, count(*) c from b where column_number > 1 and row_number > 8 and cell_type in ('s','str','inlineStr') and try_cast(value_text as double) is null group by 1 order by c desc limit 8)"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected else "error", "nbp_monetary trial bronze", bronze_stats)

        sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {bronze.TABLE: "b"})
        con.sql(f"create table {SM} as " + sql)
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = run_test(con, ROOT / f"warehouse/tests/{SM}_complete.sql", {SM: SM})
        failures[f"{SM} complete"] = len(found)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", {bronze.TABLE: "b", SM: SM})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": n(f"select count(*) from {SM}"),
            "rebuild_same": n(f"select count(*) from ({sql})") == n(f"select count(*) from {SM}"),
            "per_entity": n(f"select string_agg(entity || '=' || c || '/' || s, ' ' order by entity) from (select entity, count(*) c, count(distinct sheet_name || table_no || item_code) s from {SM} group by 1)"),
            "status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from {SM} group by 1)"),
            "units": n(f"select string_agg(coalesce(unit_code, 'NULL') || '=' || c, ' ') from (select unit_code, count(*) c from {SM} group by 1)"),
            "range": n(f"select min(period_date) || '..' || max(period_date) from {SM}"),
            "side_tables": n(f"select count(distinct entity || sheet_name) from {SM} where table_no = 2"),
            "null_label_or_title": n(f"select count(*) from {SM} where item_label is null or table_title is null"),
            "sample_bad": [list(map(str, r)) for r in con.sql(f"select entity, sheet_name, item_code, period_date, cell_status, value_text from {SM} where cell_status not in ('ok', 'not_available') or unit_code is null or item_label is null limit 4").fetchall()],
            "complete_fail": [list(map(str, r)) for r in found[:3]],
            "missing_sheets": [list(map(str, r)) for r in missing[:5]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "nbp_monetary trial silver", silver_stats)
        labels = {}
        for s in LABEL_SHEETS:
            labels[s] = n(f"""select string_agg(item_code || ':' || left(item_label, 70) || '=' || coalesce(cast(value as varchar), '-'), ' | ' order by try_cast(item_code as integer))
                from {SM} where sheet_name = '{s}' and table_no = 1 and period_date = (select max(period_date) from {SM} where sheet_name = '{s}')""")
        annotate("notice", "nbp_monetary trial labels (newest month)", labels)

        if (ROOT / f"warehouse/models/gold/{GM}.sql").exists():
            con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", {SM: SM}))
            gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
            sel = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_selected_items.sql", {SM: SM})
            gold_failures["selected_items"] = len(sel)
            series = "measure_key || '|' || geography_key || '|' || breakdown_json"
            gold_stats = {
                "rows": n(f"select count(*) from {GM}"),
                "rows_by_measure": n(f"select string_agg(measure_codes || '=' || c, ' ' order by measure_codes) from (select measure_codes, count(*) c from {GM} group by 1)"),
                "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
                "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c from {GM} group by 1)"),
                "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
                "units": n(f"select string_agg(distinct unit_code, ',') from {GM}"),
                "null_values": n(f"select count(*) from {GM} where value is null"),
                "zero_values": n(f"select count(*) from {GM} where value = 0"),
                "selected_fail": [list(map(str, r)) for r in sel[:3]],
                "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
            }
            bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
            annotate("error" if bad else "notice", "nbp_monetary trial gold", gold_stats)
            annotate("notice", "nbp_monetary trial spot values (Poland)", {
                r[0]: r[1] for r in con.sql(f"""select measure_codes, string_agg(strftime(date_key, '%Y-%m') || '=' || value, ' ' order by date_key)
                    from {GM} where date_key in ('1996-12-01', '2015-12-01', '2025-10-01', (select max(date_key) from {GM})) group by 1""").fetchall()})
            src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
            lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
            units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
            umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
            annotate("notice", "nbp_monetary trial catalogue and licence", {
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
        annotate("notice", "nbp_monetary trial cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
