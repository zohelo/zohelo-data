"""Dev trial of nbp_banking (#3464, #3465) on the branch's code: Landing and Bronze into zz_dev_3464/ (both buckets)
and namespace zz_dev_3464, each twice; Bronze profiled; the branch's two Silver models and their tests (yml tests, the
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
from ingestion.to_bronze.nbp_banking import load as bronze
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "nbp_banking"
SCRATCH = "zz_dev_3464"
LAND = f"{SCRATCH}/01_landing"
SMS = ["nbp_banking_capital_adequacy", "nbp_banking_credit_survey"]
GM = "poc_build_nbp_banking"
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
        annotate("notice" if not any(codes) and receipts else "error", "nbp_banking trial landing", landing_stats)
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
            "text_in_data": n("select string_agg(v || '=' || c, ' ') from (select trim(value_text) v, count(*) c from b where column_number > 2 and row_number > 6 and cell_type in ('s','str','inlineStr') and try_cast(value_text as double) is null group by 1 order by c desc limit 8)"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected else "error", "nbp_banking trial bronze", bronze_stats)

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
            "capital_items": n(f"select string_agg(sheet_name || '/' || item_code || '=' || c || ' ' || r, ' ' order by sheet_name, item_code) from (select sheet_name, item_code, count(*) c, min(period_label) || '..' || max(period_label) r from {c} group by 1, 2)"),
            "capital_units_zeros": n(f"select string_agg(unit_code || '=' || c || ' zeros ' || z, ' ') from (select unit_code, count(*) c, sum((value = 0)::int) z from {c} group by 1)"),
            "survey_questions": n(f"select string_agg(statistic_code || '/q' || question_no || horizon || '=' || c || '/' || i || ' ' || r, ' ' order by statistic_code, question_no) from (select statistic_code, question_no, horizon, count(*) c, count(distinct item_code) i, min(period_label) || '..' || max(period_label) r from {e} group by 1, 2, 3)"),
            "survey_zeros_range": n(f"select string_agg(statistic_code || ' zeros ' || z || ' min ' || mn || ' max ' || mx, ' ') from (select statistic_code, sum((value = 0)::int) z, round(min(value), 4) mn, round(max(value), 4) mx from {e} group by 1)"),
            "survey_april_2020": n(f"select string_agg(distinct survey_state_quarter || '->' || period_label || horizon, ' ') from {e} where source_column = 68"),
            "status": {sm: n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from {sm} group by 1)") for sm in SMS},
            "sample_bad": [list(map(str, r)) for r in con.sql(f"select sheet_name, item_code, period_date, cell_status, value_text, source_row, source_column from {c} where cell_status <> 'ok' or item_code is null or period_date is null limit 4").fetchall()]
            + [list(map(str, r)) for r in con.sql(f"select entity, question_no, item_code, period_date, cell_status, source_row, source_column from {e} where cell_status <> 'ok' or item_code is null or period_date is null limit 4").fetchall()],
            "complete_fail": {sm: [list(map(str, r)) for r in found[sm][:3]] for sm in SMS},
            "missing_sheets": [list(map(str, r)) for r in missing[:5]],
            "survey_dup_grain": n(f"select count(*) from (select 1 from {e} group by statistic_code, question_no, item_code, period_date having count(*) > 1)"),
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "nbp_banking trial silver", silver_stats)

        if (ROOT / f"warehouse/models/gold/{GM}.sql").exists():
            con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", tables))
            gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
            series = "measure_key || '|' || geography_key || '|' || breakdown_json"
            kpm = [r for f in (ROOT / "warehouse/seed_rows/kpi_measure").glob(f"{SOURCE}.csv") for r in csv.DictReader(f.open())]
            bounds = {"bank_total_capital_ratio": (5, 40), "bank_cet1_ratio": (5, 40), "credit_standards_housing_loans": (-1, 1), "credit_standards_consumer_loans": (-1, 1)}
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
            annotate("error" if bad else "notice", "nbp_banking trial gold", gold_stats)
            annotate("notice", "nbp_banking trial spot values (Poland)", {
                r[0]: r[1] for r in con.sql(f"""select replace(measure_key, 'nbp_banking:', ''), string_agg(period_label || '=' || value, ' ' order by date_key)
                    from {GM} where measure_key in ('nbp_banking:capital_adequacy:pct:total_capital_ratio', 'nbp_banking:capital_adequacy:pct:cet1_ratio', 'nbp_banking:capital_adequacy:mln_pln:own_funds', 'nbp_banking:capital_adequacy:mln_pln:own_funds_eligible_profit', 'nbp_banking:credit_survey:share:net_q8_housing_loans', 'nbp_banking:credit_survey:share:net_q8_other_consumer_loans', 'nbp_banking:credit_survey:share:diffusion_q8_housing_loans', 'nbp_banking:credit_survey:share:net_q16_housing_loans')
                    and (date_key in ('2014-01-01', '2020-01-01', '2020-04-01') or date_key >= (select max(date_key) from {GM} g2 where g2.measure_key = {GM}.measure_key) - interval 3 month) group by 1""").fetchall()})
            src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
            lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
            units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
            umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
            annotate("notice", "nbp_banking trial catalogue and licence", {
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
        annotate("notice", "nbp_banking trial cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
