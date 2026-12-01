"""Dev trial of cez_registers (#3499, #3500, #3501) on the branch's code: Landing and Bronze into zz_dev_cez_registers/
(both buckets) and namespace zz_dev_cez_registers, each twice (the second Landing run must download nothing, the second
Bronze load append nothing); Bronze profiled; the branch's Silver SQL and its tests (yml tests, the completeness
tests, the Bronze-to-Silver test); the Gold build stage with the geography map against production gold.dim_geography
(read only), its tests, the grain check by series_key x date_key and spot values for Poland; the source/licence/unit
rows. Aggregate counts and area names only (no record describes a person; Bronze holds no person field). Everything
written is removed at the end. Never merged."""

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
from ingestion.to_bronze.cez_registers import load as bronze
from ingestion.to_landing import cez_registers as landing
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "cez_registers"
SCRATCH = "zz_dev_cez_registers"
LAND = f"{SCRATCH}/01_landing"
BRONZE = {"pharmacies": "cez_registers_pharmacies", "medicinal_products": "cez_registers_products",
          "wholesalers": "cez_registers_wholesalers"}
SILVER = ("cez_pharmacies", "cez_medicinal_products", "cez_wholesalers")
GM = "poc_build_cez_registers"
MACROS = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def env(tables: dict[str, str]):
    e = jinja2.Environment()
    e.globals.update(source=lambda s, t: tables[t], ref=lambda m: tables[m], config=lambda **k: "")
    module = e.from_string(MACROS).module
    e.globals.update({k: getattr(module, k) for k in dir(module) if k.startswith("poc_")})
    return e, module


def render(path: Path, tables: dict[str, str]) -> str:
    e, _ = env(tables)
    return e.from_string(path.read_text()).render()


def landed_state(client, bucket) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def yml_tests(con, n, path: Path) -> dict[str, int]:
    failures = {}
    for model in yaml.safe_load(path.read_text())["models"]:
        name = model["name"]
        for column in model.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif test == "unique":
                    failures[f"{name} unique {c}"] = n(
                        f"select count(*) from (select {c} from {name} group by 1 having count(*) > 1)")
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
        receipts = [r for e in held for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, e, LAND))]
        files = [(k, s) for k, s in states[0] if not k.endswith(".receipt.json")]
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for _, s in files),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "held": sorted(held),
            "versions": sorted({(r["entity"], r["version_token"]) for r in receipts}),
            "file_names": sorted(r["source_url"].rsplit("/", 1)[-1][-60:] for r in receipts),
        }
        ok = not any(codes) and len(held) == 3 and states[0] == states[1]
        annotate("notice" if ok else "error", "cez_registers trial landing", landing_stats)
        if not held:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(bronze.load, 30, landing_root=LAND, namespace=SCRATCH)
            snaps = []
            for t in BRONZE.values():
                try:
                    snap = cat.load_table((SCRATCH, t)).current_snapshot()
                except Exception:  # noqa: BLE001
                    snap = None
                snaps.append(snap.snapshot_id if snap else None)
            snapshots.append(tuple(snaps))
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        tables = {}
        for entity, t in BRONZE.items():
            try:
                con.register(t, cat.load_table((SCRATCH, t)).scan().to_arrow())
                tables[t] = t
            except Exception as exc:  # noqa: BLE001
                print("no bronze table", t, exc, flush=True)
        bronze_stats = {
            "rows": {t: n(f"select count(*) from {t}") for t in tables},
            "state_dates": {t: n(f"select string_agg(distinct state_date, ',') from {t}") for t in tables},
            "files": {t: n(f"select count(distinct raw_sha256) from {t}") for t in tables},
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        if "cez_registers_pharmacies" in tables:
            bronze_stats["pharmacy_status"] = n("select string_agg(s || '=' || c, '; ') from (select status s, count(*) c "
                                                "from cez_registers_pharmacies group by 1 order by 2 desc)")
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] and len(tables) == 3 else "error",
                 "cez_registers trial bronze", bronze_stats)
        if len(tables) < 3:
            return 1

        for model in SILVER:
            con.sql(f"create table {model} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{model}.sql",
                                                       {t: t for t in BRONZE.values()}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = {}
        for model in SILVER:
            found[model] = run_test(con, ROOT / f"warehouse/tests/{model}_complete.sql", {model: model})
            failures[f"{model} complete"] = len(found[model])
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql",
                           {**{t: t for t in BRONZE.values()}, **{m: m for m in SILVER}})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": {m: n(f"select count(*) from {m}") for m in SILVER},
            "active": {"pharmacies": n("select count(*) from cez_pharmacies where is_active"),
                       "wholesalers": n("select count(*) from cez_wholesalers where is_active")},
            "voivodeship_null": {"pharmacies": n("select count(*) from cez_pharmacies where voivodeship_code is null"),
                                 "wholesalers": n("select count(*) from cez_wholesalers where voivodeship_code is null")},
            "unknown_voivodeship_names": n("select string_agg(distinct voivodeship_name, '; ') from (select "
                                           "voivodeship_name from cez_pharmacies where voivodeship_code is null union "
                                           "all select voivodeship_name from cez_wholesalers where voivodeship_code "
                                           "is null)"),
            "pharmacy_dates_empty_open_issue": n("select count(*) filter (where opening_date is null) || '/' || "
                                                 "count(*) filter (where permit_issue_date is null) from cez_pharmacies"),
            "products_without_atc": n("select count(*) from cez_medicinal_products where len(atc_codes) = 0"),
            "products_atc_max": n("select max(len(atc_codes)) from cez_medicinal_products"),
            "products_valid_until_dated": n("select count(authorisation_valid_until) from cez_medicinal_products"),
            "complete_fail": {m: [list(map(str, r)) for r in v[:5]] for m, v in found.items() if v},
            "missing_entities": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "cez_registers trial silver", silver_stats)

        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo", geo)
        _, module = env({})
        body = str(module.poc_geography__cez_registers())
        con.sql(f"create table poc_map_geography as with {body} select source_system, source_code, geography_key "
                f"from {SOURCE}")
        con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql",
                                                  {**{m: m for m in SILVER}, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "per_block": n(f"select string_agg(block_id || '=' || c || ' ' || d, '; ') from (select block_id, count(*) c, "
                           f"string_agg(distinct cast(date_key as varchar), ',') d from {GM} group by 1)"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key "
                                 f"having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c "
                                             f"from {GM} group by 1)"),
            "map_rows": n("select count(*) from poc_map_geography"),
            "map_dup_codes": n("select count(*) from (select source_code from poc_map_geography group by 1 "
                               "having count(*) > 1)"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "unmatched_codes": n(f"select string_agg(geography_source_code || '=' || c, ' ') from (select "
                                 f"geography_source_code, count(*) c from {GM} where geography_key = '_X' and is_total "
                                 f"group by 1 order by 2 desc limit 15)"),
            "powiats_with_pharmacies": n(f"select count(distinct geography_key) from {GM} where block_id = 'pharmacies' "
                                         f"and geography_source_code like '__|%'"),
            "null_or_zero_values": n(f"select count(*) from {GM} where value is null or value <= 0"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
        annotate("error" if bad else "notice", "cez_registers trial gold", gold_stats)

        def total(block, where):
            return n(f"select sum(value)::bigint from {GM} where block_id = '{block}' and is_total and {where}")

        spot = {
            "pl_active_pharmacies": total("pharmacies", "geography_source_code = 'PL'"),
            "sum_voivodeships": total("pharmacies", "geography_source_code like 'woj:%'"),
            "sum_powiats": total("pharmacies", "geography_source_code like '__|%'"),
            "pl_by_type": n(f"select string_agg(breakdown_json || '=' || value::bigint, ' ' order by value desc) from {GM} "
                            f"where block_id = 'pharmacies' and geography_source_code = 'PL' and not is_total"),
            "mazowieckie_14": total("pharmacies", "geography_source_code = 'woj:14'"),
            "warszawa_powiat": n(f"select string_agg(geography_source_code || '>' || geography_key || '=' || value::bigint,"
                                 f" ' ') from {GM} where block_id = 'pharmacies' and is_total and "
                                 f"geography_key = 'TERC:1465'"),
            "pl_products": total("medicinal_products", "true"),
            "products_by_type": n(f"select string_agg(breakdown_json || '=' || value::bigint, ' ') from {GM} where "
                                  f"block_id = 'medicinal_products' and breakdown_json like '%product_type%'"),
            "products_by_procedure_sum": n(f"select sum(value)::bigint from {GM} where block_id = 'medicinal_products' "
                                           f"and breakdown_json like '%procedure_type%'"),
            "atc_groups": n(f"select string_agg(json_extract_string(breakdown_json, '$.atc_group') || '=' || "
                            f"value::bigint, ' ' order by value desc) from {GM} where block_id = 'medicinal_products' "
                            f"and breakdown_json like '%atc_group%'"),
            "pl_active_wholesalers": total("wholesalers", "geography_source_code = 'PL'"),
            "wholesalers_sum_voivodeships": total("wholesalers", "geography_source_code like 'woj:%'"),
            "wholesalers_by_type": n(f"select string_agg(breakdown_json || '=' || value::bigint, ' ') from {GM} where "
                                     f"block_id = 'wholesalers' and geography_source_code = 'PL' and not is_total"),
        }
        annotate("notice", "cez_registers trial values (Poland)", spot)
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv")
               for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv")
                 for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        annotate("notice", "cez_registers trial catalogue", {
            "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
            "licence_row": {k: v for k, v in lic.get(src[0]["licence_key"], {"missing": True}).items()
                            if k in ("licence_key", "commercial_ok", "url", "missing")},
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
        annotate("notice", "cez_registers trial cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                           "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
