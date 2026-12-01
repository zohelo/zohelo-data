"""Dev trial of cez_care_reports (#3516) on the branch's code: Landing and Bronze into zz_dev_cez_care/ (both buckets)
and namespace zz_dev_cez_care, each twice (the second Landing run must download nothing, the second Bronze load append
nothing); Bronze profiled; the branch's Silver SQL and its tests (yml tests, the completeness test, the
Bronze-to-Silver test); the Gold build stage with the geography map against production gold.dim_geography (read
only), its tests, the grain check by series_key x date_key and spot values for Poland; the source/licence/unit rows.
Aggregate statistical tables only (no record describes a person). Everything written is removed at the end."""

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
from ingestion.to_bronze.cez_care_reports import load as bronze
from ingestion.to_landing import cez_care_reports as landing
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "cez_care_reports"
SCRATCH = "zz_dev_cez_care"
LAND = f"{SCRATCH}/01_landing"
SM, GM = "cez_care_values", "poc_build_cez_care_reports"
CELLS = "cez_care_reports_cells"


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
                failures[f"{name} unique"] = n(
                    f"select count(*) from (select 1 from {name} group by {expr} having count(*) > 1)"
                )
        for column in model.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"{name} accepted_values {c}"] = n(
                        f"select count(*) from {name} where {c} is not null "
                        f"and cast({c} as varchar) not in (select v from allowed)"
                    )
                    bad = con.sql(f"select distinct cast({c} as varchar) from {name} where {c} is not null and "
                                  f"cast({c} as varchar) not in (select v from allowed) limit 8").fetchall()
                    if bad:
                        print("ACCEPTED_VALUES", name, c, bad, flush=True)
    return failures


def run_test(con, path: Path, tables: dict[str, str]) -> list:
    return con.sql(f"select * from ({render(path, tables)}) limit 8").fetchall()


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
            codes.append(quiet(landing.extract, 60, landing_root=LAND))
            seconds.append(round(time.monotonic() - t0))
            states.append(landed_state(client, land_bucket))
        held = landing.held(LAND)
        verify_rc = quiet(bulk_file.main, SOURCE, "verify", landing_root=LAND, specs=[{"entity": e} for e in held])
        files = [k for k, _ in states[0] if not k.endswith(".receipt.json")]
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "entities_held": len(held),
            "per_dataset": {d: sum(1 for e in held if e.endswith(f"_d{d}")) for d in sorted({e.rsplit('_d', 1)[1] for e in held})},
        }
        ok = not any(codes) and len(held) == 65 and states[0] == states[1]
        annotate("notice" if ok else "error", "cez_care_reports trial landing", landing_stats)
        if not held:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(bronze.load, 30, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, CELLS)).current_snapshot()
            snapshots.append(snap.snapshot_id if snap else None)
        cells = cat.load_table((SCRATCH, CELLS)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con.register("b", cells)
        for row in con.sql("select entity, count(*), max(row_number), max(column_number), "
                           "string_agg(distinct cell_type, ','), count(distinct sheet_name) from b group by 1 order by 1").fetchall():
            print("BRONZE", row, flush=True)
        bronze_stats = {
            "cells": cells.num_rows,
            "entities": n("select count(distinct entity) from b"),
            "files": n("select count(distinct raw_sha256) from b"),
            "cell_types": n("select string_agg(cell_type || '=' || c, ' ') from (select cell_type, count(*) c from b group by 1)"),
            "xlsx_entities": n("select count(distinct entity) from b where cell_type <> 'csv'"),
            "non_numeric_below_row_9_cols_2_plus": n(
                "select string_agg(v || '=' || c, ' | ') from (select left(trim(value_text), 25) v, count(*) c from b "
                "where row_number > 9 and column_number > 1 and not regexp_full_match(trim(value_text), "
                "'-?[0-9]+([.,][0-9]+)?') group by 1 order by 2 desc limit 12)"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "cez_care_reports trial bronze",
                 bronze_stats)

        con.sql(f"create table {SM} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {CELLS: "b"}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = run_test(con, ROOT / f"warehouse/tests/{SM}_complete.sql", {SM: SM})
        failures[f"{SM} complete"] = len(found)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", {CELLS: "b", SM: SM})
        failures["entities_in_silver"] = len(missing)
        for row in con.sql(f"select table_code, report_year, count(*), count(distinct area_code), count(distinct column_number), "
                           f"min(source_note) from {SM} group by all order by 1, 2").fetchall():
            print("SILVER", row, flush=True)
        silver_stats = {
            "rows": n(f"select count(*) from {SM}"),
            "per_year": n(f"select string_agg(report_year || ' (d' || dataset_id || ')=' || c, ' ' order by report_year) from "
                          f"(select report_year, dataset_id, count(*) c from {SM} group by all)"),
            "per_table": n(f"select string_agg(table_code || '=' || c, ' ') from (select table_code, count(*) c from {SM} group by 1 order by 1)"),
            "areas": n(f"select string_agg(area_level || '=' || c, ' ') from (select area_level, count(distinct area_code) c from {SM} group by 1)"),
            "powiats_per_entity_min_max": n(f"select min(c) || '..' || max(c) from (select entity, count(distinct area_code) c from {SM} "
                                            f"where area_level = 'powiat' group by 1)"),
            "zeros": n(f"select count(*) from {SM} where value = 0"),
            "non_integer_values": n(f"select count(*) from {SM} where value <> floor(value)"),
            "mz06_source_lines": n(f"select string_agg(distinct dataset_id || ':' || right(source_note, 9) || '>' || period_label, ' ') "
                                   f"from {SM} where report_form = 'MZ-06'"),
            "complete_fail": [list(map(str, r)) for r in found[:6]],
            "missing_entities": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "cez_care_reports trial silver", silver_stats)

        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo", geo)
        macro = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()
        body = macro.split(f"{{% macro poc_geography__{SOURCE}() %}}")[1].split("{% endmacro %}")[0]
        con.sql(f"create table poc_map_geography as with {body} select source_system, source_code, geography_key "
                f"from {SOURCE}")
        con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql",
                                                  {SM: SM, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "per_block": n(f"select string_agg(block_id || '=' || c, ' ') from (select block_id, count(*) c from {GM} group by 1)"),
            "measures": n(f"select count(distinct measure_key) from {GM}"),
            "measure_names_per_key_max": n(f"select max(c) from (select measure_key, count(distinct measure_name) c from {GM} group by 1)"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
            "dates": n(f"select string_agg(distinct block_id || ':' || date_key || '=' || period_label, ' ') from {GM}"),
            "map_dup_codes": n("select count(*) from (select source_code from poc_map_geography group by 1 having count(*) > 1)"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "unmatched_codes": n(f"select string_agg(geography_source_code || '=' || c, ' ') from (select geography_source_code, "
                                 f"count(*) c from {GM} where geography_key = '_X' group by 1 order by 2 desc limit 15)"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
        annotate("error" if bad else "notice", "cez_care_reports trial gold", gold_stats)
        spot = {
            "pl_phc_declared_c02": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by date_key) from {GM} "
                                     f"where measure_codes = 'phc_declarations_c02' and geography_key = 'PL'"),
            "pl_pupils_active_care_all_c09": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by date_key) "
                                               f"from {GM} where measure_codes = 'school_nurses_all_c09' and geography_key = 'PL'"),
            "pl_children_active_care_c02": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by date_key) "
                                             f"from {GM} where measure_codes = 'active_care_children_c02' and geography_key = 'PL'"),
            "warszawa_1465_phc_c02": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by date_key) from {GM} "
                                       f"where measure_codes = 'phc_declarations_c02' and geography_source_code = '1465'"),
            "powiat_sum_vs_pl_phc_2023": n(f"select sum(value)::bigint from {GM} where measure_codes = 'phc_declarations_c02' "
                                           f"and length(geography_source_code) = 4 and period_label = '2023'"),
            "woj_sum_c09_2023_24": n(f"select sum(value)::bigint from {GM} where measure_codes = 'school_nurses_all_c09' "
                                     f"and geography_key <> 'PL' and period_label = '2023/2024'"),
            "names": n(f"select string_agg(distinct measure_codes || ': ' || measure_name, ' | ') from {GM} where measure_codes in "
                       f"('phc_declarations_c02', 'school_nurses_all_c09', 'preventive_exams_c03')"),
            "mazowieckie": n(f"select string_agg(distinct geography_source_code || '>' || geography_key, ' ') from {GM} "
                             f"where geography_source_code in ('MAZOWIECKIE', '1465', '0201', 'PL')"),
        }
        annotate("notice", "cez_care_reports trial values (Poland)", spot)
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv")
               for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv")
                 for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        annotate("notice", "cez_care_reports trial catalogue", {
            "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
            "licence_row": lic.get(src[0]["licence_key"], "MISSING"),
            "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
            "gold_units": n(f"select string_agg(distinct unit_code, ',') from {GM}"),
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
        annotate("notice", "cez_care_reports trial cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                              "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
