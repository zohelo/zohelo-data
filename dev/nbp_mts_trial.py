"""Dev trial of PLG-043 (nbp_markets, Treasury auction yields, #3509) and PLG-048 (nbp_bop services, trade in services
by partner, #3510) on the branch's code: per source, Landing and Bronze into zz_dev_3509/ (both buckets) and namespace
zz_dev_3509, each twice; every Silver model of the source with its yml tests, completeness and Bronze-to-Silver tests;
the Gold build stage (and nbp_bop's per-block stage for the new table) with its tests, the grain check by series_key x
date_key, the KPI measures with bounds, spot values for Poland, the source/licence/unit rows. Everything written is
removed at the end (finally). Prints counts and aggregate statistics only (no record describes a person). Never merged."""

from __future__ import annotations

import csv
import importlib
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
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = "zz_dev_3509"
LAND = f"{SCRATCH}/01_landing"
MACROS = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text()
BOUNDS = {
    "exports_services": (1e5, 1e6),
    "imports_services": (5e4, 1e6),
}


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = MACROS + re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def landed_state(client, bucket, source) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/{source}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def yml_tests(con, n, path: Path) -> dict[str, int]:
    failures = {}
    for model in yaml.safe_load(path.read_text())["models"]:
        name = model["name"]
        for test in model.get("tests", []):
            if "unique" in test:
                expr = test["unique"]["column_name"]
                failures[f"{name} unique {expr[:40]}"] = n(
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
                        f"select count(*) from {name} where {c} is not null"
                        f" and cast({c} as varchar) not in (select v from allowed)"
                    )
    return failures


def run_test(con, path: Path, tables: dict[str, str]) -> list:
    return con.sql(f"select * from ({render(path, tables)}) limit 5").fetchall()


def land_and_load(client, land_bucket, cat, con, n, source, label):
    loader = importlib.import_module(f"ingestion.to_bronze.{source}.load")
    states, codes = [], []
    for attempt in (1, 2):
        codes.append(quiet(bulk_file.main, source, "load", landing_root=LAND))
        states.append(landed_state(client, land_bucket, source))
        if attempt == 1:
            time.sleep(10)
    inspect_rc = quiet(bulk_file.main, source, "inspect", landing_root=LAND)
    verify_rc = quiet(bulk_file.main, source, "verify", landing_root=LAND)
    receipts = [
        r
        for s in bulk_file.declaration(source)
        for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(source, s["entity"], LAND))
    ]
    snapshots = []
    for _attempt in (1, 2):
        quiet(loader.load, 30, landing_root=LAND, namespace=SCRATCH)
        snap = cat.load_table((SCRATCH, loader.TABLE)).current_snapshot()
        snapshots.append(snap.snapshot_id if snap else None)
    rows = cat.load_table((SCRATCH, loader.TABLE)).scan().to_arrow()
    try:
        rejected = cat.load_table((SCRATCH, loader.REJECTED)).scan().to_arrow().to_pylist()
    except Exception:  # noqa: BLE001
        rejected = []
    view = f"b_{source}"
    con.register(view, rows)
    stats = {
        "landing_files": len([k for k, _ in states[0] if not k.endswith(".receipt.json")]),
        "landing_bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
        "landing_exit": codes,
        "inspect_exit": inspect_rc,
        "verify_exit": verify_rc,
        "landing_second_run_unchanged": states[0] == states[1],
        "versions": {r["entity"]: r["version_token"] for r in receipts},
        "bronze_rows": rows.num_rows,
        "bronze_per_entity": n(
            f"select string_agg(entity || '=' || c || '/' || s || '/m' || m, ' ' order by entity) from (select entity,"
            f" count(*) c, count(distinct sheet_name) s, count(*) filter (where cell_type = 'merge') m from {view}"
            " group by 1)"
        ),
        "bronze_dup_cells": n(
            f"select count(*) from (select 1 from {view} group by raw_sha256, sheet_name, row_number, column_number,"
            " cell_type = 'merge' having count(*) > 1)"
        ),
        "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
        "bronze_second_run_unchanged": snapshots[0] == snapshots[1],
    }
    ok = not any(codes) and receipts and not rejected and stats["bronze_second_run_unchanged"]
    annotate("notice" if ok else "error", f"{label} trial landing and bronze", stats)
    return loader, view, bool(receipts)


def silver(con, n, source, models, tables, label, extra) -> dict:
    rebuild = {}
    for sm in models:
        sql = render(ROOT / f"warehouse/models/silver/{source}/{sm}.sql", tables)
        con.sql(f"create table {sm} as " + sql)
        rebuild[sm] = n(f"select count(*) from ({sql})") == n(f"select count(*) from {sm}")
        tables[sm] = sm
    failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{source}/_{source}.yml")
    found = {}
    for sm in models:
        if (ROOT / f"warehouse/tests/{sm}_complete.sql").exists():
            found[sm] = run_test(con, ROOT / f"warehouse/tests/{sm}_complete.sql", tables)
            failures[f"{sm} complete"] = len(found[sm])
        else:
            found[sm] = []
    for t in sorted((ROOT / "warehouse/tests").glob(f"{source}_*.sql")):
        if t.stem.endswith("_complete") or t.stem.endswith("_entities_in_silver"):
            continue
        failures[t.stem] = len(run_test(con, t, tables))
    ent = ROOT / f"warehouse/tests/{source}_entities_in_silver.sql"
    missing = run_test(con, ent, tables) if ent.exists() else []
    failures["entities_in_silver"] = len(missing)
    stats = {
        "rows": {sm: n(f"select count(*) from {sm}") for sm in models},
        "rebuild_same": rebuild,
        **extra(),
        "complete_fail": {sm: [list(map(str, r)) for r in found[sm][:3]] for sm in models if found[sm]},
        "missing_sheets": [list(map(str, r)) for r in missing[:5]],
        "tests_run": len(failures),
        "test_failures": {k: v for k, v in failures.items() if v} or "none",
    }
    annotate("notice" if not any(failures.values()) else "error", f"{label} trial silver", stats)
    return tables


def gold(con, n, source, gm, tables, label, spot_keys, spot_where="true"):
    con.sql(f"create table {gm} as " + render(ROOT / f"warehouse/models/gold/{gm}.sql", tables))
    gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{source}.yml")
    series = "measure_key || '|' || geography_key || '|' || breakdown_json"
    kp = ROOT / f"warehouse/seed_rows/kpi_measure/{source}.csv"
    kpm = list(csv.DictReader(kp.open())) if kp.exists() else []
    kpi_rows = {}
    for r in kpm:
        lo, hi = BOUNDS[r["kpi_key"]]
        key = r["measure_key_pattern"]
        kpi_rows[r["kpi_key"]] = [
            n(f"select count(*) from {gm} where measure_key = '{key}'"),
            n(f"select count(*) from {gm} where measure_key = '{key}' and (value < {lo} or value > {hi})"),
        ]
    stats = {
        "rows": n(f"select count(*) from {gm}"),
        "rows_by_block_freq": n(
            f"select string_agg(block_id || '/' || frequency || '=' || c || ' m' || m, ' ' order by 1) from (select"
            f" block_id, frequency, count(*) c, count(distinct measure_key) m from {gm} group by 1, 2)"
        ),
        "dup_series_date": n(f"select count(*) from (select 1 from {gm} group by {series}, date_key having count(*) > 1)"),
        "frequencies_per_measure_max": n(
            f"select max(c) from (select measure_key, count(distinct frequency) c from {gm} group by 1)"
        ),
        "date_range": n(f"select min(date_key) || '..' || max(date_key) from {gm}"),
        "null_values": n(f"select count(*) from {gm} where value is null"),
        "zero_values": n(f"select count(*) from {gm} where value = 0"),
        "is_total": n(f"select string_agg(t || '=' || c, ' ') from (select is_total::varchar t, count(*) c from {gm} group by 1)"),
        "status": n(
            f"select string_agg(observation_status_key || '=' || c, ' ') from (select observation_status_key, count(*) c"
            f" from {gm} group by 1)"
        ),
        "kpi_rows_and_out_of_range": kpi_rows,
        "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
    }
    bad = any(gold_failures.values()) or stats["dup_series_date"] or any(v[1] or not v[0] for v in kpi_rows.values())
    src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{source}.csv").open()))
    lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
    units = {r["unit_key"] for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
    umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{source}.csv").open()))
    stats["catalogue"] = {
        "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
        "licence_row_found": src[0]["licence_key"] in lic,
        "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
        "gold_units": n(f"select string_agg(distinct unit_code, ',') from {gm}"),
    }
    annotate("error" if bad else "notice", f"{label} trial gold", stats)
    keys = ", ".join(f"'{k}'" for k in spot_keys)
    annotate(
        "notice",
        f"{label} trial spot values (Poland)",
        {
            r[0]: r[1]
            for r in con.sql(
                f"""select regexp_replace(measure_key, '^[a-z_]+:', '') || ' ' || breakdown_json,
                string_agg(period_label || '=' || value, ' ' order by date_key)
                from (select *, row_number() over (partition by measure_key, breakdown_json order by date_key desc) k
                      from {gm} where measure_key in ({keys}) and ({spot_where}))
                where k <= 3 group by 1 order by 1 limit 10"""
            ).fetchall()
        },
    )


def main(argv) -> int:
    client = s3()
    land_bucket = req("STORAGE_LANDING_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    os.environ["GITHUB_ACTIONS"] = "true"
    started = time.monotonic()
    try:
        # PLG-043: nbp_markets (accumulating snapshots)
        loader, view, landed = land_and_load(client, land_bucket, cat, con, n, "nbp_markets", "nbp_markets")
        if landed:
            ay = "nbp_markets_auction_yields"
            sql = render(ROOT / f"warehouse/models/silver/nbp_markets/{ay}.sql", {loader.TABLE: view})

            def extra_markets():
                # a second, synthetic copy (one yield changed, one new auction date) checks the snapshot rule:
                # newest copy wins per line x auction date, values_seen counts the disagreement
                con.sql(
                    f"""create table b_fake as select * from {view} union all
                    select * replace ('fake' || raw_sha256 as raw_sha256, source_version || 'z' as source_version,
                      case when sheet_name = 'PL' and column_number = 2 and row_number = (select min(row_number)
                        from {view} where sheet_name = 'PL' and column_number = 2 and try_cast(value_text as double)
                        is not null) then '9.999' else value_text end as value_text) from {view}"""
                )
                fake = con.sql(render(ROOT / f"warehouse/models/silver/nbp_markets/{ay}.sql",
                                      {loader.TABLE: "b_fake"})).fetchall()
                cols = [d[0] for d in con.sql(render(ROOT / f"warehouse/models/silver/nbp_markets/{ay}.sql",
                                                     {loader.TABLE: "b_fake"})).description]
                rows = [dict(zip(cols, r)) for r in fake]
                return {
                    "lines": n(
                        f"select string_agg(line_code || '@' || auction_date || '=' || value, ' ' order by term,"
                        f" line_code) from {ay}"
                    ),
                    "by_type": n(
                        f"select string_agg(security_type || '/' || term || '=' || c, ' ') from (select security_type,"
                        f" term, count(*) c from {ay} group by 1, 2)"
                    ),
                    "bronze_yield_cells": n(
                        f"select count(*) from {view} where sheet_name = 'PL' and column_number = 2"
                        " and try_cast(value_text as double) is not null"
                    ),
                    "synthetic_two_copies": {
                        "rows": len(rows),
                        "values_seen_2": sum(1 for r in rows if r["values_seen"] == 2),
                        "snapshots_2": sum(1 for r in rows if r["snapshots"] == 2),
                        "newest_value_kept": sum(1 for r in rows if r["value"] == 9.999),
                    },
                }

            tables = silver(con, n, "nbp_markets", [ay], {loader.TABLE: view}, "nbp_markets", extra_markets)
            keys = [r[0] for r in con.sql(f"select distinct 'nbp_markets:auction_yields:pct:' || line_code from {ay}"
                                          " where line_code in ('tbill_33w', 'ok0128', 'ws0447', 'ds1035')").fetchall()]
            gold(con, n, "nbp_markets", "poc_build_nbp_markets", tables, "nbp_markets", keys)

        # PLG-048: nbp_bop services (all four workbooks, so the existing model is checked for unchanged rows)
        loader, view, landed = land_and_load(client, land_bucket, cat, con, n, "nbp_bop", "nbp_bop")
        if landed:
            sv = "nbp_bop_services"

            def extra_bop():
                return {
                    "observations_rows_existing_model": n("select count(*) from nbp_bop_observations"),
                    "observations_entities": n("select string_agg(distinct entity, ',') from nbp_bop_observations"),
                    "services_by_flow": n(
                        f"select string_agg(flow || '=' || c || ' ' || r, ' ') from (select flow, count(*) c,"
                        f" min(year) || '..' || max(year) r from {sv} group by 1)"
                    ),
                    "partners_items": n(f"select count(distinct partner_name) || '/' || count(distinct item_code) from {sv}"),
                    "bronze_data_records_with_value": n(
                        f"select count(*) from {view} where entity = 'services' and sheet_name = 'Data'"
                        " and row_number > 1 and column_number = 6"
                    ),
                    "bronze_data_records": n(
                        f"select count(distinct row_number) from {view} where entity = 'services' and sheet_name = 'Data'"
                        " and row_number > 1"
                    ),
                    "zeros_negatives": n(f"select sum((value = 0)::int) || '/' || sum((value < 0)::int) from {sv}"),
                    "status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c"
                                f" from {sv} group by 1)"),
                }

            tables = silver(con, n, "nbp_bop", ["nbp_bop_observations", sv], {loader.TABLE: view}, "nbp_bop", extra_bop)
            gold(
                con, n, "nbp_bop", "poc_build_nbp_bop", tables, "nbp_bop",
                ["nbp_bop:services:PLN:credit:S", "nbp_bop:services:PLN:debit:S", "nbp_bop:services:PLN:net:S"],
                "breakdown_json in ('{\"partner\":\"World\"}', '{\"partner\":\"Germany\"}')",
            )
            # per-block stage of the new table (warehouse/observations.py applies it to the table's files)
            stage = (ROOT / "warehouse/entity/gold_nbp_bop_services_build.sql").read_text()
            con.sql(f"create table pb as select * from ({stage.replace('from silver as s', 'from ' + sv + ' as s')})")
            series = "measure_key || '|' || geography_key || '|' || breakdown_json"
            annotate("notice", "nbp_bop trial per-block stage nbp_bop_services", {
                "rows": n("select count(*) from pb"),
                "measures": n("select count(distinct measure_key) from pb"),
                "series": n(f"select count(distinct {series}) from pb"),
                "dup_series_date": n(f"select count(*) from (select 1 from pb group by {series}, date_key having count(*) > 1)"),
                "null_keys": n("select count(*) from pb where measure_key is null or date_key is null or value is null"),
                "silver_ok_rows": n(f"select count(*) from {sv} where cell_status = 'ok'"),
            })
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = MACROS + re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def landed_state(client, bucket, source) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/{source}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def yml_tests(con, n, path: Path) -> dict[str, int]:
    failures = {}
    for model in yaml.safe_load(path.read_text())["models"]:
        name = model["name"]
        for test in model.get("tests", []):
            if "unique" in test:
                expr = test["unique"]["column_name"]
                failures[f"{name} unique {expr[:40]}"] = n(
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
                        f"select count(*) from {name} where {c} is not null"
                        f" and cast({c} as varchar) not in (select v from allowed)"
                    )
    return failures


def run_test(con, path: Path, tables: dict[str, str]) -> list:
    return con.sql(f"select * from ({render(path, tables)}) limit 5").fetchall()


def land_and_load(client, land_bucket, cat, con, n, source, label):
    loader = importlib.import_module(f"ingestion.to_bronze.{source}.load")
    states, codes = [], []
    for attempt in (1, 2):
        codes.append(quiet(bulk_file.main, source, "load", landing_root=LAND))
        states.append(landed_state(client, land_bucket, source))
        if attempt == 1:
            time.sleep(10)
    inspect_rc = quiet(bulk_file.main, source, "inspect", landing_root=LAND)
    verify_rc = quiet(bulk_file.main, source, "verify", landing_root=LAND)
    receipts = [
        r
        for s in bulk_file.declaration(source)
        for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(source, s["entity"], LAND))
    ]
    snapshots = []
    for _attempt in (1, 2):
        quiet(loader.load, 30, landing_root=LAND, namespace=SCRATCH)
        snap = cat.load_table((SCRATCH, loader.TABLE)).current_snapshot()
        snapshots.append(snap.snapshot_id if snap else None)
    rows = cat.load_table((SCRATCH, loader.TABLE)).scan().to_arrow()
    try:
        rejected = cat.load_table((SCRATCH, loader.REJECTED)).scan().to_arrow().to_pylist()
    except Exception:  # noqa: BLE001
        rejected = []
    view = f"b_{source}"
    con.register(view, rows)
    stats = {
        "landing_files": len([k for k, _ in states[0] if not k.endswith(".receipt.json")]),
        "landing_bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
        "landing_exit": codes,
        "inspect_exit": inspect_rc,
        "verify_exit": verify_rc,
        "landing_second_run_unchanged": states[0] == states[1],
        "versions": {r["entity"]: r["version_token"] for r in receipts},
        "bronze_rows": rows.num_rows,
        "bronze_per_entity": n(
            f"select string_agg(entity || '=' || c || '/' || s || '/m' || m, ' ' order by entity) from (select entity,"
            f" count(*) c, count(distinct sheet_name) s, count(*) filter (where cell_type = 'merge') m from {view}"
            " group by 1)"
        ),
        "bronze_dup_cells": n(
            f"select count(*) from (select 1 from {view} group by raw_sha256, sheet_name, row_number, column_number,"
            " cell_type = 'merge' having count(*) > 1)"
        ),
        "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
        "bronze_second_run_unchanged": snapshots[0] == snapshots[1],
    }
    ok = not any(codes) and receipts and not rejected and stats["bronze_second_run_unchanged"]
    annotate("notice" if ok else "error", f"{label} trial landing and bronze", stats)
    return loader, view, bool(receipts)


def silver(con, n, source, models, tables, label, extra) -> dict:
    rebuild = {}
    for sm in models:
        sql = render(ROOT / f"warehouse/models/silver/{source}/{sm}.sql", tables)
        con.sql(f"create table {sm} as " + sql)
        rebuild[sm] = n(f"select count(*) from ({sql})") == n(f"select count(*) from {sm}")
        tables[sm] = sm
    failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{source}/_{source}.yml")
    found = {}
    for sm in models:
        if (ROOT / f"warehouse/tests/{sm}_complete.sql").exists():
            found[sm] = run_test(con, ROOT / f"warehouse/tests/{sm}_complete.sql", tables)
            failures[f"{sm} complete"] = len(found[sm])
        else:
            found[sm] = []
    for t in sorted((ROOT / "warehouse/tests").glob(f"{source}_*.sql")):
        if t.stem.endswith("_complete") or t.stem.endswith("_entities_in_silver"):
            continue
        failures[t.stem] = len(run_test(con, t, tables))
    ent = ROOT / f"warehouse/tests/{source}_entities_in_silver.sql"
    missing = run_test(con, ent, tables) if ent.exists() else []
    failures["entities_in_silver"] = len(missing)
    stats = {
        "rows": {sm: n(f"select count(*) from {sm}") for sm in models},
        "rebuild_same": rebuild,
        **extra(),
        "complete_fail": {sm: [list(map(str, r)) for r in found[sm][:3]] for sm in models if found[sm]},
        "missing_sheets": [list(map(str, r)) for r in missing[:5]],
        "tests_run": len(failures),
        "test_failures": {k: v for k, v in failures.items() if v} or "none",
    }
    annotate("notice" if not any(failures.values()) else "error", f"{label} trial silver", stats)
    return tables


def gold(con, n, source, gm, tables, label, spot_keys, spot_where="true"):
    con.sql(f"create table {gm} as " + render(ROOT / f"warehouse/models/gold/{gm}.sql", tables))
    gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{source}.yml")
    series = "measure_key || '|' || geography_key || '|' || breakdown_json"
    kp = ROOT / f"warehouse/seed_rows/kpi_measure/{source}.csv"
    kpm = list(csv.DictReader(kp.open())) if kp.exists() else []
    kpi_rows = {}
    for r in kpm:
        lo, hi = BOUNDS[r["kpi_key"]]
        key = r["measure_key_pattern"]
        kpi_rows[r["kpi_key"]] = [
            n(f"select count(*) from {gm} where measure_key = '{key}'"),
            n(f"select count(*) from {gm} where measure_key = '{key}' and (value < {lo} or value > {hi})"),
        ]
    stats = {
        "rows": n(f"select count(*) from {gm}"),
        "rows_by_block_freq": n(
            f"select string_agg(block_id || '/' || frequency || '=' || c || ' m' || m, ' ' order by 1) from (select"
            f" block_id, frequency, count(*) c, count(distinct measure_key) m from {gm} group by 1, 2)"
        ),
        "dup_series_date": n(f"select count(*) from (select 1 from {gm} group by {series}, date_key having count(*) > 1)"),
        "frequencies_per_measure_max": n(
            f"select max(c) from (select measure_key, count(distinct frequency) c from {gm} group by 1)"
        ),
        "date_range": n(f"select min(date_key) || '..' || max(date_key) from {gm}"),
        "null_values": n(f"select count(*) from {gm} where value is null"),
        "zero_values": n(f"select count(*) from {gm} where value = 0"),
        "is_total": n(f"select string_agg(t || '=' || c, ' ') from (select is_total::varchar t, count(*) c from {gm} group by 1)"),
        "status": n(
            f"select string_agg(observation_status_key || '=' || c, ' ') from (select observation_status_key, count(*) c"
            f" from {gm} group by 1)"
        ),
        "kpi_rows_and_out_of_range": kpi_rows,
        "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
    }
    bad = any(gold_failures.values()) or stats["dup_series_date"] or any(v[1] or not v[0] for v in kpi_rows.values())
    src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{source}.csv").open()))
    lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv") for r in csv.DictReader(f.open())}
    units = {r["unit_key"] for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv") for r in csv.DictReader(f.open())}
    umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{source}.csv").open()))
    stats["catalogue"] = {
        "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
        "licence_row_found": src[0]["licence_key"] in lic,
        "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
        "gold_units": n(f"select string_agg(distinct unit_code, ',') from {gm}"),
    }
    annotate("error" if bad else "notice", f"{label} trial gold", stats)
    keys = ", ".join(f"'{k}'" for k in spot_keys)
    annotate(
        "notice",
        f"{label} trial spot values (Poland)",
        {
            r[0]: r[1]
            for r in con.sql(
                f"""select regexp_replace(measure_key, '^[a-z_]+:', '') || ' ' || breakdown_json,
                string_agg(period_label || '=' || value, ' ' order by date_key)
                from (select *, row_number() over (partition by measure_key, breakdown_json order by date_key desc) k
                      from {gm} where measure_key in ({keys}) and ({spot_where}))
                where k <= 3 group by 1 order by 1 limit 10"""
            ).fetchall()
        },
    )


def main(argv) -> int:
    client = s3()
    land_bucket = req("STORAGE_LANDING_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    os.environ["GITHUB_ACTIONS"] = "true"
    started = time.monotonic()
    try:
        # PLG-037: nbp_banking (all its workbooks, so the two older Silver models are checked too)
        loader, view, landed = land_and_load(client, land_bucket, cat, con, n, "nbp_banking", "nbp_banking")
        if landed:
            sec = "nbp_banking_sector"
            new = ", ".join(f"'{e}'" for e in NEW)

            def extra_banking():
                return {
                    "sector_by_entity": n(
                        f"select string_agg(entity || '=' || c || '/s' || s || '/i' || i || ' ' || r, ' ' order by 1)"
                        f" from (select entity, count(*) c, count(distinct sheet_name) s, count(distinct item_code) i,"
                        f" min(period_text) || '..' || max(period_text) r from {sec} group by 1)"
                    ),
                    "bronze_numeric_cells_new": n(
                        f"select count(*) from {view} where entity in ({new}) and cell_type = 'n'"
                        " and try_cast(value_text as double) is not null"
                    ),
                    "frequency": n(
                        f"select string_agg(frequency || '=' || c || '/s' || s, ' ') from (select frequency, count(*) c,"
                        f" count(distinct entity || sheet_name) s from {sec} group by 1)"
                    ),
                    "markers": n(
                        f"select string_agg(m || '=' || c, ' ') from (select coalesce(period_marker, 'none') m,"
                        f" count(*) c from {sec} group by 1 order by 1)"
                    ),
                    "zeros_negatives": n(f"select sum((value = 0)::int) || '/' || sum((value < 0)::int) from {sec}"),
                    "status": n(
                        f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c"
                        f" from {sec} group by 1)"
                    ),
                    "longest_path": n(f"select max(length(item_path)) from {sec}"),
                    "sample_paths": [
                        list(map(str, r))
                        for r in con.sql(
                            f"select distinct sheet_name, item_code, left(item_path, 110) from {sec} where entity ="
                            " 'banking_sector' and sheet_name in ('Loans Large Corp, SME', 'Deposits')"
                            " order by 1, 2 limit 5"
                        ).fetchall()
                    ],
                    "sample_bad": [
                        list(map(str, r))
                        for r in con.sql(
                            f"select entity, sheet_name, period_text, cell_status, source_row, source_column from {sec}"
                            " where cell_status <> 'ok' or item_code is null or unit_code is null limit 4"
                        ).fetchall()
                    ],
                }

            tables = silver(
                con,
                n,
                "nbp_banking",
                ["nbp_banking_capital_adequacy", "nbp_banking_credit_survey", sec],
                {loader.TABLE: view},
                "nbp_banking",
                extra_banking,
            )
            gold(
                con,
                n,
                "nbp_banking",
                "poc_build_nbp_banking",
                tables,
                "nbp_banking",
                [
                    "nbp_banking:banking_sector:mln_pln:assets_f3e908c7",
                    "nbp_banking:banking_sector:mln_pln:deposits_623b3876",
                    "nbp_banking:capital_adequacy:pct:total_capital_ratio",
                ],
            )

        # PLG-042: nbp_monetary_policy
        loader, view, landed = land_and_load(
            client, land_bucket, cat, con, n, "nbp_monetary_policy", "nbp_monetary_policy"
        )
        if landed:
            mp = "nbp_monetary_policy_rates"

            def extra_mp():
                return {
                    "items": n(
                        f"select string_agg(item_code || '=' || c || ' ' || r || ' [' || mn || ',' || mx || ']', ' '"
                        f" order by 1) from (select item_code, count(*) c, min(period_label) || '..' || max(period_label)"
                        f" r, min(value) mn, max(value) mx from {mp} group by 1)"
                    ),
                    "status": n(
                        f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c"
                        f" from {mp} group by 1)"
                    ),
                    "bronze_numeric_cells": n(
                        f"select count(*) from {view} where cell_type = 'n' and try_cast(value_text as double) is not null"
                    ),
                    "sheets": n(f"select string_agg(distinct entity || ':' || sheet_name, ' ') from {view}"),
                }

            tables = silver(
                con, n, "nbp_monetary_policy", [mp], {loader.TABLE: view}, "nbp_monetary_policy", extra_mp
            )
            gold(
                con,
                n,
                "nbp_monetary_policy",
                "poc_build_nbp_monetary_policy",
                tables,
                "nbp_monetary_policy",
                [
                    "nbp_monetary_policy:monetary_policy_rates:pct:reference_rate",
                    "nbp_monetary_policy:monetary_policy_rates:pct:reserve_ratio_deposits",
                    "nbp_monetary_policy:monetary_policy_rates:pct:required_reserves_rate",
                ],
            )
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
        left = sum(
            len(p.get("Contents", []))
            for b in (land_bucket, req("STORAGE_LAKEHOUSE_BUCKET_NAME"))
            for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/")
        )
        annotate(
            "notice",
            "trial cleanup",
            {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left,
             "seconds_total": round(time.monotonic() - started)},
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
