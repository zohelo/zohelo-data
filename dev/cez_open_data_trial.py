"""Dev trial of cez_open_data (#3436, #3437) on the branch's code: Landing and Bronze into zz_dev_cez/ (both buckets)
and namespace zz_dev_cez, each twice (the second Landing run must download nothing, the second Bronze load append
nothing); Bronze profiled; the branch's Silver SQL and its tests (yml tests, the completeness tests, the
Bronze-to-Silver test); the Gold build stage with the geography map against production gold.dim_geography (read
only), its tests, the grain check by series_key x date_key and spot values for Poland; the source/licence/unit rows.
Aggregate counts only (no record describes a person). Everything written is removed at the end. Never merged."""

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
from ingestion.to_bronze.cez_open_data import load as bronze
from ingestion.to_landing import cez_open_data as landing
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "cez_open_data"
SCRATCH = "zz_dev_cez"
LAND = f"{SCRATCH}/01_landing"
SV, SP, GM = "cez_vaccinations", "cez_prescriptions", "poc_build_cez_open_data"
ROWS = "cez_open_data_rows"


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


MEASURES = jinja2.Environment().from_string((ROOT / "warehouse/macros/sources/cez_open_data.sql").read_text()).module


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(
        source=lambda s, t: tables[t], ref=lambda m: tables[m],
        poc_cez_open_data_measures=MEASURES.poc_cez_open_data_measures,
    )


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
        specs, summary = landing.discover()
        files = [k for k, _ in states[0] if not k.endswith(".receipt.json")]
        receipts = [r for e in held for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, e, LAND))]
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "entities_listed": len(specs),
            "held": sorted(held),
            "newest": summary["newest"],
            "resources_per_entity": summary["resources_per_entity"],
            "without_file": summary["without_file"],
            "other_resources": summary["other_resources"][:5],
            "versions": sorted({(r["entity"], r["version_token"]) for r in receipts}),
        }
        ok = not any(codes) and len(held) == 5 and states[0] == states[1]
        annotate("notice" if ok else "error", "cez_open_data trial landing", landing_stats)
        if not held:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(bronze.load, 30, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, ROWS)).current_snapshot()
            snapshots.append(snap.snapshot_id if snap else None)
        rows = cat.load_table((SCRATCH, ROWS)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con.register("b", rows)
        bronze_stats = {
            "rows": rows.num_rows,
            "per_entity": n("select string_agg(entity || '=' || c, ' ' order by entity) from (select entity, count(*) c "
                            "from b group by 1)"),
            "files": n("select count(distinct raw_sha256) from b"),
            "lt5_cells": n("select string_agg(entity || '=' || c, ' ') from (select entity, count(*) c from b where "
                           "'<5' in (trim(col_3), trim(col_4), trim(col_5)) group by 1)"),
            "empty_cells": n("select count(*) from b where trim(col_1) = '' or trim(col_2) = '' or trim(col_3) = ''"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "cez_open_data trial bronze",
                 bronze_stats)

        for model in (SV, SP):
            con.sql(f"create table {model} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{model}.sql",
                                                       {ROWS: "b"}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = {}
        for model in (SV, SP):
            found[model] = run_test(con, ROOT / f"warehouse/tests/{model}_complete.sql", {model: model})
            failures[f"{model} complete"] = len(found[model])
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", {ROWS: "b", SV: SV, SP: SP})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": {m: n(f"select count(*) from {m}") for m in (SV, SP)},
            "per_measure": n(f"select string_agg(measure_code || '=' || c || ' ' || lo || '..' || hi, '; ') from ("
                             f"select measure_code, count(*) c, min(period_label) lo, max(period_label) hi from {SV} "
                             f"group by 1 union all select measure_code, count(*), min(period_label), max(period_label) "
                             f"from {SP} group by 1)"),
            "status": n(f"select string_agg(measure_code || ':' || value_status || '=' || c, ' ') from (select "
                        f"measure_code, value_status, count(*) c from {SV} group by all union all select measure_code, "
                        f"value_status, count(*) from {SP} group by all)"),
            "zero_values": n(f"select (select count(*) from {SV} where value = 0) || '/' || "
                             f"(select count(*) from {SP} where value = 0)"),
            "covid_powiat_codes": n(f"select count(distinct area_code) from {SV} where measure_code = 'covid_persons'"),
            "rx_months_lt16": n(f"select count(*) from (select period_start from {SP} where entity = "
                                f"'rx_voivodeship_monthly' and area_code <> '_BRAK_DANYCH' group by 1 having "
                                f"count(distinct area_code) < 16)"),
            "complete_fail": {m: [list(map(str, r)) for r in v[:5]] for m, v in found.items()},
            "missing_entities": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "cez_open_data trial silver", silver_stats)

        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo", geo)
        macro = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()
        body = macro.split(f"{{% macro poc_geography__{SOURCE}() %}}")[1].split("{% endmacro %}")[0]
        con.sql(f"create table poc_map_geography as with {body} select source_system, source_code, geography_key "
                f"from {SOURCE}")
        con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql",
                                                  {SV: SV, SP: SP, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "per_measure": n(f"select string_agg(measure_key || ' ' || frequency || '=' || c, '; ') from (select "
                             f"measure_key, frequency, count(*) c from {GM} group by all order by 1)"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key "
                                 f"having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c "
                                             f"from {GM} group by 1)"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "unmatched_codes": n(f"select string_agg(geography_source_code || '=' || c, ' ') from (select "
                                 f"geography_source_code, count(*) c from {GM} where geography_key = '_X' group by 1)"),
            "map_rows": n("select count(*) from poc_map_geography"),
            "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "zero_values": n(f"select count(*) from {GM} where value = 0"),
            "min_covid_day": n(f"select min(value) from {GM} where measure_codes = 'covid_persons'"),
            "empty_atc_per_month_max": n(f"select max(c) || ' in ' || count(*) || ' months' from (select period_start, "
                                         f"count(*) c from {SP} where atc_code = '_EMPTY' group by 1)"),
            "zero_by_measure": n(f"select string_agg(measure_codes || '=' || c, ' ') from (select measure_codes, "
                                 f"count(*) c from {GM} where value = 0 group by 1)"),
            "max_covid_day": n(f"select max(value) from {GM} where measure_codes = 'covid_persons'"),
            "max_rx_month": n(f"select max(value) from {GM} where measure_codes = 'rx_voivodeship'"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
        annotate("error" if bad else "notice", "cez_open_data trial gold", gold_stats)
        spot = {
            "covid_2026_10_powiaty": n(f"select count(*) || ' rows, sum ' || sum(value) from {GM} where measure_codes = "
                                       f"'covid_persons' and date_key >= date '2026-10-01'"),
            "covid_warszawa_1465_2026_10": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by "
                                             f"date_key desc) from (select * from {GM} where measure_codes = "
                                             f"'covid_persons' and geography_source_code = '1465' order by date_key "
                                             f"desc limit 5)"),
            "flu_mazowieckie_2022_10_sum": n(f"select sum(value) from {GM} where measure_codes = 'flu_persons' and "
                                             f"geography_source_code = 'MAZOWIECKIE' and period_label like '2022-10%'"),
            "staff_2022_farmaceuta_apteka": n(f"select string_agg(measure_codes || '=' || value::bigint, ' ') from {GM} "
                                              f"where period_label = '2022' and breakdown_json like '%FARMACEUTA%APTEKA%'"),
            "rx_2026_09_mazowieckie": n(f"select string_agg(breakdown_json || '=' || value::bigint, ' ') from {GM} where "
                                        f"measure_codes = 'rx_voivodeship' and period_label = '2026-09' and "
                                        f"geography_source_code = 'MAZOWIECKIE'"),
            "mazowieckie_geography_key": n(f"select distinct geography_key from {GM} where geography_source_code = "
                                           f"'MAZOWIECKIE'"),
            "rx_2026_09_dispensed_16": n(f"select count(*) || ' voiv, sum ' || sum(value)::bigint from {GM} where "
                                         f"measure_codes = 'rx_voivodeship' and period_label = '2026-09' and "
                                         f"breakdown_json = '{{\"status\":\"Zrealizowana\"}}'"),
            "rx_atc_top_2023_05": n(f"select string_agg(breakdown_json || '=' || value::bigint, ' ') from (select * from "
                                    f"{GM} where measure_codes = 'rx_atc' and period_label = '2023-05' order by value "
                                    f"desc limit 3)"),
        }
        annotate("notice", "cez_open_data trial values (Poland)", spot)
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv")
               for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv")
                 for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        annotate("notice", "cez_open_data trial catalogue", {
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
        annotate("notice", "cez_open_data trial cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                           "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
