"""Dev trial of nbp_financial (#3468, #3469) on the branch's code: Landing and Bronze into zz_dev_3468/ (both buckets)
and namespace zz_dev_3468, each twice; Bronze profiled; the branch's two Silver models and their tests (yml tests, the
completeness tests, the Bronze-to-Silver test); the Gold build stage with its tests, the grain check by series_key x
date_key, the value-range bounds of the KPI measures and spot values for Poland, and the source/licence/unit rows.
Everything written is removed at the end (finally). Never merged."""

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
from ingestion.to_bronze.nbp_financial import load as bronze
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "nbp_financial"
SCRATCH = "zz_dev_3468"
LAND = f"{SCRATCH}/01_landing"
SMS = ["nbp_financial_accounts", "nbp_financial_investment_funds"]
GM = "poc_build_nbp_financial"
MACROS = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text()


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
        annotate("notice" if not any(codes) and receipts else "error", "nbp_financial trial landing", landing_stats)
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
            "dup_cells": n("select count(*) from (select 1 from b group by raw_sha256, sheet_name, row_number, column_number having count(*) > 1)"),
            "per_sheet": n("select string_agg(entity || '/' || sheet_name || '=' || c, ' ' order by entity, sheet_name) from (select entity, sheet_name, count(*) c from b group by 1, 2)"),
            "fund_markers": n("select string_agg(v || '=' || c, ' ') from (select trim(value_text) v, count(*) c from b where entity = 'investment_funds' and column_number > 1 and row_number > 4 and try_cast(value_text as double) is null and length(trim(value_text)) < 6 group by 1 order by c desc limit 8)"),
            "fa_value_text": n("select string_agg(v || '=' || c, ' ') from (select cell_type v, count(*) c from b where entity <> 'investment_funds' and sheet_name = 'Dane - Data' and row_number > 1 and column_number = (select max(column_number) from b b2 where b2.entity = b.entity and b2.sheet_name = 'Dane - Data') group by 1)"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected else "error", "nbp_financial trial bronze", bronze_stats)

        tables = {bronze.TABLE: "b"}
        rebuild = {}
        for sm in SMS:
            sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{sm}.sql", tables)
            con.sql(f"create table {sm} as " + sql)
            rebuild[sm] = n(f"select count(*) from ({sql})") == n(f"select count(*) from {sm}")
            tables[sm] = sm
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = {}
        for sm in SMS:
            found[sm] = run_test(con, ROOT / f"warehouse/tests/{sm}_complete.sql", tables)
            failures[f"{sm} complete"] = len(found[sm])
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", tables)
        failures["entities_in_silver"] = len(missing)
        c, e = SMS
        silver_stats = {
            "rows": {sm: n(f"select count(*) from {sm}") for sm in SMS},
            "rebuild_same": rebuild,
            "fa_entities": n(f"select string_agg(entity || '=' || c || ' series ' || k || ' ' || r || ' zeros ' || z, '; ' order by entity) from (select entity, count(*) c, count(distinct concat_ws('|', consolidation, data_type, item, instrument, sector, debtor, creditor)) k, min(period_label) || '..' || max(period_label) r, sum((value = 0)::int) z from {c} group by 1)"),
            "fa_dup_grain": n(f"select count(*) from (select 1 from {c} group by entity, consolidation, data_type, item, instrument, sector, debtor, creditor, period_date having count(*) > 1)"),
            "fa_null_keys": n(f"select count(*) from {c} where period_date is null or instrument is null or sector is null or debtor is null or creditor is null or item is null or data_type is null or unit_code is null"),
            "fa_status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from {c} group by 1)"),
            "funds_sheets": n(f"select string_agg(sheet_name || '=' || c || ' items ' || i || ' ' || r || ' ' || u, '; ' order by sheet_name) from (select sheet_name, count(*) c, count(distinct item_code) i, min(period_label) || '..' || max(period_label) r, string_agg(distinct unit_code, ',') u from {e} group by 1)"),
            "funds_status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from {e} group by 1)"),
            "funds_estimated": n(f"select string_agg(sheet_name || '=' || c, ' ') from (select sheet_name, count(*) c from {e} where is_estimated group by 1)"),
            "funds_zeros": n(f"select count(*) from {e} where value = 0"),
            "funds_null_keys": n(f"select count(*) from {e} where item_code is null or period_date is null or unit_code is null"),
            "sample_bad": [list(map(str, r)) for r in con.sql(f"select entity, period_label, instrument, sector, cell_status, value_text, source_row from {c} where cell_status <> 'ok' or period_date is null or unit_code is null limit 3").fetchall()]
            + [list(map(str, r)) for r in con.sql(f"select sheet_name, item_code, period_date, cell_status, value_text, source_row, source_column from {e} where cell_status not in ('ok', 'confidential', 'not_available') or item_code is null or period_date is null limit 3").fetchall()],
            "complete_fail": {sm: [list(map(str, r))[:6] for r in found[sm][:3]] for sm in SMS},
            "missing_parts": [list(map(str, r)) for r in missing[:5]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "nbp_financial trial silver", silver_stats)

        if (ROOT / f"warehouse/models/gold/{GM}.sql").exists():
            con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", tables))
            gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
            series = "measure_key || '|' || geography_key || '|' || breakdown_json"
            kpm = [r for f in (ROOT / "warehouse/seed_rows/kpi_measure").glob(f"{SOURCE}.csv") for r in csv.DictReader(f.open())]
            bounds = {"household_net_financial_worth": (1e5, 1e7), "investment_funds_net_assets": (1e4, 5e6)}
            out_of_range = {}
            for r in kpm:
                lo, hi = bounds[r["kpi_key"]]
                out_of_range[r["kpi_key"]] = [n(f"select count(*) from {GM} where measure_key = '{r['measure_key_pattern']}'"),
                                              n(f"select count(*) from {GM} where measure_key = '{r['measure_key_pattern']}' and (value < {lo} or value > {hi})")]
            gold_stats = {
                "rows": n(f"select count(*) from {GM}"),
                "rows_by_block_freq": n(f"select string_agg(block_id || '/' || frequency || '=' || c || ' m' || m, ' ' order by 1) from (select block_id, frequency, count(*) c, count(distinct measure_key) m from {GM} group by 1, 2)"),
                "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
                "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c from {GM} group by 1)"),
                "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
                "units": n(f"select string_agg(distinct unit_code, ',') from {GM}"),
                "null_values": n(f"select count(*) from {GM} where value is null"),
                "zero_values": n(f"select count(*) from {GM} where value = 0"),
                "all_zero_measures": n(f"select count(*) from (select measure_key from {GM} group by 1 having max(abs(value)) = 0)"),
                "status": n(f"select string_agg(observation_status_key || '=' || c, ' ') from (select observation_status_key, count(*) c from {GM} group by 1)"),
                "kpi_measure_rows_and_out_of_range": out_of_range,
                "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
            }
            bad = any(gold_failures.values()) or gold_stats["dup_series_date"] or any(v[1] or not v[0] for v in out_of_range.values())
            annotate("error" if bad else "notice", "nbp_financial trial gold", gold_stats)
            spot = ["financial_accounts:mln_pln:q.s.b.bf90_b9f.s14", "financial_accounts:mln_pln:q.s.a.f22.s14",
                    "financial_accounts:mln_pln:q.t.b.bf90_b9f.s13", "financial_accounts:mln_pln:a_ncon.s.b.bf90_b9f.s14",
                    "financial_accounts:mln_pln:wtw.f22_f29.s121_s122_s123.s14_s15",
                    "investment_funds:mln_pln:tab2.net_assets_value_total", "investment_funds:number:tab1.number_of_entities_end_of_the_period.investment_funds",
                    "investment_funds:mln_pln:tab6.sales_and_redemptions_transactions_of_open_end_and.sales"]
            annotate("notice", "nbp_financial trial spot values (Poland)", {
                r[0]: r[1] for r in con.sql(f"""select replace(measure_key, 'nbp_financial:', ''), string_agg(period_label || '=' || value || case when observation_status_key <> 'ok' then '(' || observation_status_key || ')' else '' end, ' ' order by date_key)
                    from {GM} where replace(measure_key, 'nbp_financial:', '') in ({", ".join("'" + x + "'" for x in spot)})
                    and (date_key in ('2003-10-01', '2010-04-01', '2022-04-01', '2025-01-01') or date_key >= (select max(date_key) from {GM} g2 where g2.measure_key = {GM}.measure_key) - interval 6 month) group by 1""").fetchall()})
            src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
            lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
            units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
            umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
            annotate("notice", "nbp_financial trial catalogue and licence", {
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
        annotate("notice", "nbp_financial trial cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
