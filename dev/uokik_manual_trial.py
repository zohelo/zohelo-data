"""Dev trial of uokik_decisions on the owner's manual route (#3330, O48; test branch only, never merged).

Copies the owner's export (read only from 01_landing/uokik_decisions/snapshot/data/uokik.json) into the scratch drop
folder zz_dev_3330/01_landing/uokik_decisions/manual/2026-11-30/uokik.json; then the branch's code: landing extract
(shared bulk_file pattern, manual drop) twice, inspect and verify; bronze load twice into namespace zz_dev_3330; the
Silver SQL with its yml tests and both completeness tests; the Gold entity table and the build stage with their tests,
the grain by series_key x date_key and the yearly counts for Poland. Prints keys, statuses and counts only, never a
cell, party, subject, category name or decision number. Everything written is removed in `finally`.
Argument `local`: a synthetic export, no R2 (SQL smoke test on a workstation).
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
SOURCE = "uokik_decisions"
SCRATCH = "zz_dev_3330"
LAND = f"{SCRATCH}/01_landing"
PROD_KEY = "01_landing/uokik_decisions/snapshot/data/uokik.json"
DROP_KEY = f"{LAND}/{SOURCE}/manual/2026-11-30/uokik.json"
SM, EM, GM = "uokik_decisions", "uokik_decision", "poc_build_uokik_decisions"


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
                expr = test["unique"]["column_name"]
                failures[f"{name} unique"] = n(f"select count(*) from (select 1 from {name} group by {expr} having count(*) > 1)")
        for column in model.get("columns", []):
            for test in column.get("tests", []):
                c = column["name"]
                if test == "not_null":
                    failures[f"{name} not_null {c}"] = n(f"select count(*) from {name} where {c} is null")
                elif test == "unique":
                    failures[f"{name} unique {c}"] = n(f"select count(*) from (select 1 from {name} group by {c} having count(*) > 1)")
                elif isinstance(test, dict) and "accepted_values" in test:
                    values = [str(v) for v in test["accepted_values"]["arguments"]["values"]]
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [values])
                    failures[f"{name} accepted_values {c}"] = n(
                        f"select count(*) from {name} where {c} is not null and cast({c} as varchar) not in (select v from allowed)"
                    )
    return failures


def warehouse(con, bronze_table: str, out) -> None:
    """Silver, tests, Gold entity table and build stage over the Bronze table registered as `b`."""
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    con.sql(f"create or replace table {SM} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {bronze_table: "b"}))
    fails = yml_tests(con, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
    for test in ("uokik_decisions_complete", "uokik_decisions_entries_in_silver"):
        rows = con.sql(f"select * from ({render(ROOT / f'warehouse/tests/{test}.sql', {bronze_table: 'b', SM: SM})})").fetchall()
        fails[test] = len(rows)
    rebuilt = n(f"select count(*) from ({render(ROOT / f'warehouse/models/silver/{SOURCE}/{SM}.sql', {bronze_table: 'b'})})")
    out("silver", {
        "rows": n(f"select count(*) from {SM}"), "rows_on_rebuild": rebuilt,
        "unids": n(f"select count(distinct unid) from {SM}"),
        "unids_in_2_categories": n(f"select count(*) from (select unid from {SM} group by 1 having count(*) > 1)"),
        "categories": n(f"select count(distinct category_key) from {SM}"),
        "number_status": n(f"select string_agg(number_status || '=' || c, ' ') from (select number_status, count(*) c from {SM} group by 1)"),
        "date_status": n(f"select string_agg(date_status || '=' || c, ' ') from (select date_status, count(*) c from {SM} group by 1)"),
        "years": n(f"select min(decision_year) || '..' || max(decision_year) from {SM}"),
        "date_year_ne_year_category": n(f"select count(*) from {SM} where year(decision_date) <> try_cast(year_category as int)"),
        "departments": n(f"select count(distinct department_code) from {SM}"),
        "concentration_rows": n(f"select count(*) from {SM} where is_concentration"),
        "empty_category_rows": n(f"select count(*) from {SM} where category = ''"),
        "test_failures": {k: v for k, v in fails.items() if v} or "none", "tests_run": len(fails),
    })
    con.sql("create or replace table poc_map_geography as select 'uokik_decisions' as source_system, 'PL' as source_code, 'PL' as geography_key")
    con.sql(f"create or replace table {EM} as " + render(ROOT / f"warehouse/models/gold/{EM}.sql", {SM: SM}))
    con.sql(f"create or replace table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql", {SM: SM, "poc_map_geography": "poc_map_geography"}))
    gfails = yml_tests(con, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
    series = "measure_key || '|' || geography_key || '|' || breakdown_json"
    out("gold", {
        "entity_rows": n(f"select count(*) from {EM}"), "entity_null_number": n(f"select count(*) from {EM} where decision_number is null"),
        "build_rows": n(f"select count(*) from {GM}"), "measures": n(f"select count(distinct measure_key) from {GM}"),
        "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key having count(*) > 1)"),
        "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c from {GM} group by 1)"),
        "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
        "zero_or_null_values": n(f"select count(*) from {GM} where value is null or value = 0"),
        "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
        "provisional": n(f"select string_agg(distinct period_label, ',') from {GM} where observation_status_key = 'provisional'"),
        "category_sum_ge_total_all_years": n(f"""select bool_and(c >= t) from (select date_key, sum(value) filter (where measure_key like '%:category:%') c,
            sum(value) filter (where measure_key = 'uokik_decisions:decisions:decisions:total:annual') t from {GM} group by 1)"""),
        "test_failures": {k: v for k, v in gfails.items() if v} or "none", "tests_run": len(gfails),
    })
    out("values Poland (decisions total | concentration) per year", {
        r[0]: r[1] for r in con.sql(f"""select period_label, string_agg(cast(value as bigint)::varchar, ' | ' order by block_id desc)
            from {GM} where is_total and period_label::int >= 2015 group by 1 order by 1""").fetchall()})


def local() -> int:
    """Synthetic export through decode and the SQL (no R2)."""
    from ingestion.to_bronze.uokik_decisions import load as bronze

    cell = "[<b>]Numer decyzji: [</b>]{n}[<br>][<b>]Data decyzji: [</b>]{d}[<br>]Przedmiot X[<br>]Strona Y"
    entries = [
        {"@position": "1", "@noteid": "8000", "@siblings": "2", "@children": "1", "@descendants": "2",
         "entrydata": [{"@columnnumber": "0", "@name": "$3", "text": {"0": "[<b>]Kategoria Ł[</b>]"}}]},
        {"@position": "1.1", "@noteid": "8001", "@siblings": "1", "@children": "2", "@descendants": "2",
         "entrydata": [{"@columnnumber": "1", "@name": "$4", "text": {"0": "[<b>]2025[</b>]"}}]},
        {"@position": "1.1.1", "@noteid": "a1", "@siblings": "2", "@unid": "AA",
         "entrydata": [{"@columnnumber": "2", "@name": "$15", "text": {"0": cell.format(n="DKK-WA-12/2025", d="03.02.2025")}}]},
        {"@position": "1.1.2", "@noteid": "a2", "@siblings": "2", "@unid": "BB",
         "entrydata": [{"@columnnumber": "2", "@name": "$15", "text": {"0": cell.format(n="DOZiK-6/2025", d="15.12.2025")}}]},
        {"@position": "2", "@noteid": "8002", "@siblings": "2", "@children": "1", "@descendants": "1",
         "entrydata": [{"@columnnumber": "0", "@name": "$3", "text": {"0": "[<b>] [</b>]"}}]},
        {"@position": "2.1", "@noteid": "8003", "@siblings": "1", "@children": "1", "@descendants": "1",
         "entrydata": [{"@columnnumber": "1", "@name": "$4", "text": {"0": "2024"}}]},
        {"@position": "2.1.1", "@noteid": "a3", "@siblings": "1", "@unid": "AA",
         "entrydata": [{"@columnnumber": "2", "@name": "$15", "text": {"0": cell.format(n="-/", d="01.01.2024")}}]},
    ]  # fmt: skip
    body = json.dumps({"@timestamp": "20261130T071935,00Z", "@toplevelentries": "2", "viewentry": entries}).encode()
    receipt = {"entity": "view_www_wszystkie", "sha256": "x" * 64, "version_token": "20261130T000000Z",
               "ingested_at": "20261130T120000Z"}  # fmt: skip
    con = duckdb.connect()
    con.register("b", bronze.decode(body, receipt))
    warehouse(con, bronze.TABLE, lambda t, d: print(t, json.dumps(d, default=str)))
    print(con.sql(f"select unid, decision_number, number_status, department_code, decision_date, category, category_key, is_concentration from {SM}").fetchall())
    bad = dict(json.loads(body))
    bad["@toplevelentries"] = "3"
    try:
        bronze.decode(json.dumps(bad).encode(), receipt)
    except ValueError as exc:
        print("rejected as expected:", exc)
    return 0


def main(argv) -> int:
    if argv[:1] == ["local"]:
        return local()
    from ingestion.common import bronze_files as bf
    from ingestion.common.r2 import catalog, req, s3
    from ingestion.common.report import annotate
    from ingestion.to_bronze.uokik_decisions import load as bronze
    from ingestion.to_landing.patterns import bulk_file

    def out(title, data, level="notice"):
        bad = isinstance(data, dict) and data.get("test_failures") not in (None, "none")
        os.environ["GITHUB_ACTIONS"] = "true"
        annotate("error" if bad else level, f"uokik trial {title}", data)
        os.environ["GITHUB_ACTIONS"] = "false"

    client, land_bucket, lake_bucket = s3(), req("STORAGE_LANDING_BUCKET_NAME"), req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    os.environ["GITHUB_ACTIONS"] = "false"  # the shared code's own annotations go to the log only
    started = time.monotonic()

    def scratch_keys():
        return sorted((o["Key"], o["Size"]) for b in (land_bucket,) for p in client.get_paginator("list_objects_v2").paginate(
            Bucket=b, Prefix=f"{SCRATCH}/") for o in p.get("Contents", []))  # fmt: skip

    try:
        client.copy_object(Bucket=land_bucket, Key=DROP_KEY, CopySource={"Bucket": land_bucket, "Key": PROD_KEY})
        codes, states = [], []
        for _ in (1, 2):
            codes.append(bulk_file.main(SOURCE, "load", landing_root=LAND))
            states.append(scratch_keys())
        inspect_rc = bulk_file.main(SOURCE, "inspect", landing_root=LAND)
        verify_rc = bulk_file.main(SOURCE, "verify", landing_root=LAND)
        receipts = bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, "view_www_wszystkie", LAND))
        r = receipts[-1] if receipts else {}
        out("landing", {
            "exit_codes": codes, "inspect_exit": inspect_rc, "verify_exit": verify_rc, "receipts": len(receipts),
            "objects_after_run1": len(states[0]), "second_run_wrote_nothing": states[0] == states[1],
            "version": r.get("version_token"), "basis": r.get("version_basis"), "size": r.get("size_bytes"),
            "detail_keys": sorted((r.get("detail") or {}).keys()), "drop_named": bool((r.get("detail") or {}).get("drop")),
            "object_under": (r.get("object") or {}).get("key", "")[: len(LAND) + 40],
        }, "notice" if not any(codes) and receipts else "error")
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
            "rows": rows.num_rows, "files": n("select count(distinct raw_sha256) from b"),
            "by_depth": n("select string_agg(d || '=' || c, ' ') from (select len(string_split(position, '.')) d, count(*) c from b group by 1 order by 1)"),
            "decisions_unid": n("select count(unid) from b"), "null_cells": n("select count(*) from b where cell is null"),
            "dup_positions": n("select count(*) from (select position from b group by 1 having count(*) > 1)"),
            "toplevel": n("select max(toplevel_entries) from b"), "second_load_appended_nothing": snaps[0] == snaps[1],
            "rejected": [(x.get("entity"), str(x.get("error") or x.get("reason") or "")[:200]) for x in rejected],
        }, "notice" if not rejected else "error")
        warehouse(con, bronze.TABLE, out)
        out("cleanup pending", {"seconds": round(time.monotonic() - started)})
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
        left = sum(len(p.get("Contents", [])) for b in (land_bucket, lake_bucket)
                   for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/"))  # fmt: skip
        os.environ["GITHUB_ACTIONS"] = "true"
        prod = client.head_object(Bucket=land_bucket, Key=PROD_KEY)["ContentLength"]
        annotate("notice" if not left else "error", "uokik trial cleanup",
                 {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left, "production_export_untouched_bytes": prod})  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
