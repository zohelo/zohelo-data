"""Dev trial of sw_statistics (#3428) on the branch's code: Landing and Bronze into zz_dev_3428/ (both buckets) and
namespace zz_dev_3428, each twice (the second Landing run must download nothing, the second Bronze load append
nothing); Bronze profiled; the branch's Silver SQL and its tests (yml tests, the completeness test, the
Bronze-to-Silver test); the Gold build stage with its tests, the grain check by series_key x date_key and spot values
for Poland; the source/licence/unit rows; the site's own words on reuse (the listing page and pages it links about
reuse). Everything written is removed at the end (finally). Never merged."""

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
from ingestion.common import gus_publications
from ingestion.common.r2 import catalog, req, s3
from ingestion.common.report import annotate
from ingestion.to_landing import sw_statistics as landing
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "sw_statistics"
SCRATCH = "zz_dev_3428"
LAND = f"{SCRATCH}/01_landing"
SM, GM = "sw_statistics_monthly", "poc_build_sw_statistics"
CELLS = "sw_statistics_cells"


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


MACROS = jinja2.Environment().from_string((ROOT / "warehouse/macros/xlsx_cells.sql").read_text()).module


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(
        source=lambda s, t: tables[t], ref=lambda m: tables[m], xlsx_newest_cells=MACROS.xlsx_newest_cells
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
    return failures


def run_test(con, path: Path, tables: dict[str, str]) -> list:
    return con.sql(f"select * from ({render(path, tables)}) limit 5").fetchall()


def reuse_words() -> dict:
    """What sw.gov.pl says about reuse: keyword snippets of the listing page and of up to three pages it links whose
    link text is about reuse, copyright or terms (one request at a time)."""
    import requests

    words = re.compile(r"ponown\w* wykorzyst\w*|licencj\w*|prawa autorskie|prawo autorskie|copyright|creative commons|"
                       r"warunki korzystania|regulamin|klauzul\w*", re.I)
    out: dict = {}
    with landing.site_tls():
        links = gus_publications._links(landing.LISTING)
        page = requests.get(landing.LISTING, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=60).text
        text = re.sub(r"<[^>]+>", " ", page)
        out["listing"] = [" ".join(text[max(0, m.start() - 80): m.end() + 120].split()) for m in words.finditer(text)][:4]
        about = [(h, t) for h, t in links if words.search(t) or re.search(r"autorsk|wykorzyst|deklaracj", t, re.I)][:3]
        out["links"] = about
        for href, title in about:
            time.sleep(3)
            body = requests.get(href, headers={"User-Agent": bulk_file.USER_AGENT}, timeout=60).text
            plain = " ".join(re.sub(r"<[^>]+>", " ", body).split())
            out[title[:40]] = [plain[max(0, m.start() - 100): m.end() + 200] for m in words.finditer(plain)][:3]
    return out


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
        with landing.site_tls():
            specs, summary = landing.discover()
        files = [k for k, _ in states[0] if not k.endswith(".receipt.json")]
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "months_listed": len(specs),
            "held": len(held),
            "first_last": [summary["first"], summary["last"]],
            "corrected": summary["corrected"],
            "gaps": summary["gaps"],
            "odd_link_texts": summary["odd_link_texts"],
            "months_not_once": summary["months_not_once"],
            "version_basis": sorted({r["version_basis"] for r in held.values()}),
        }
        ok = not any(codes) and held and states[0] == states[1] and len(held) == len(specs)
        annotate("notice" if ok else "error", "sw_statistics trial landing", landing_stats)
        if not held:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(gus_publications.bronze_load, SOURCE, sorted(held), landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, CELLS)).current_snapshot()
            snapshots.append(snap.snapshot_id if snap else None)
        rows = cat.load_table((SCRATCH, CELLS)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con.register("b", rows)
        bronze_stats = {
            "rows": rows.num_rows,
            "files": n("select count(distinct raw_sha256) from b"),
            "entities": n("select count(distinct entity) from b"),
            "sheets_per_file": n("select min(c) || '..' || max(c) from (select raw_sha256, count(distinct sheet_name) c "
                                 "from b group by 1)"),
            "dup_cells": n("select count(*) from (select 1 from b group by raw_sha256, sheet_name, row_number, "
                           "column_number having count(*) > 1)"),
            "titles_t1_t2_t4_per_file": n(
                "select string_agg(distinct c, ',') from (select raw_sha256, count(*) filter (where "
                "regexp_matches(trim(value_text), '^TABL\\.\\s*[124]\\b')) c from b where row_number = 1 and "
                "column_number = 1 group by 1)"
            ),
            "rejected": [(x.get("entity"), (x.get("error") or x.get("reason") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "sw_statistics trial bronze",
                 bronze_stats)

        sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SM}.sql", {CELLS: "b"})
        con.sql(f"create table {SM} as " + sql)
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = run_test(con, ROOT / f"warehouse/tests/{SM}_complete.sql", {SM: SM})
        failures[f"{SM} complete"] = len(found)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_months_in_silver.sql", {CELLS: "b", SM: SM})
        failures["months_in_silver"] = len(missing)
        silver_stats = {
            "rows": n(f"select count(*) from {SM}"),
            "per_table": n(f"select string_agg(table_code || '=' || c, ' ') from (select table_code, count(*) c "
                           f"from {SM} group by 1 order by 1)"),
            "months": n(f"select count(distinct entity) || ' ' || min(entity) || '..' || max(entity) from {SM}"),
            "cell_status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c "
                             f"from {SM} group by 1)"),
            "non_numeric_texts": n(f"select string_agg(distinct value_text, ' | ') from {SM} where cell_status <> 'ok'"),
            "districts": n(f"select string_agg(distinct breakdown_code, ',') from {SM} where table_code = "
                           f"'t2_districts'"),
            "districts_per_month": n(f"select string_agg(distinct c::varchar, ',') from (select entity, count(distinct "
                                     f"breakdown_code) c from {SM} where table_code = 't2_districts' group by 1)"),
            "rows_per_month": n(f"select min(c) || '..' || max(c) from (select entity, count(*) c from {SM} group by 1)"),
            "zero_values": n(f"select count(*) from {SM} where value = 0"),
            "complete_fail": [list(map(str, r)) for r in found[:3]],
            "missing_months": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "sw_statistics trial silver", silver_stats)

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
            "measures": n(f"select count(distinct measure_key) from {GM}"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key "
                                 f"having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c "
                                             f"from {GM} group by 1)"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "null_measure_names": n(f"select count(*) from {GM} where measure_name is null"),
            "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "zero_values": n(f"select count(*) from {GM} where value = 0"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"] or gold_stats["unmatched_geography"]
        annotate("error" if bad else "notice", "sw_statistics trial gold", gold_stats)
        spot = con.sql(f"""
            select period_label, string_agg(measure_codes || coalesce(json_extract_string(breakdown_json, '$.sex'), '')
                || '=' || cast(value as varchar), ' ' order by measure_codes)
            from {GM}
            where period_label in ('2020-09', '2020-12', '2022-09', '2025-05', '2026-04', '2026-10')
                and breakdown_json in ('{{}}', '{{"sex":"F"}}')
                and measure_codes in ('total', 'capacity_registered', 'held_registered', 'occupancy_residential')
                and block_id = 'monthly' and measure_key not like '%t2_districts%'
            group by 1 order by 1""").fetchall()
        annotate("notice", "sw_statistics trial values (Poland)", {r[0]: r[1] for r in spot})
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv")
               for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv")
                 for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        try:
            words = reuse_words()
        except Exception as exc:  # noqa: BLE001
            words = {"error": str(exc)[:200]}
        annotate("notice", "sw_statistics trial catalogue, licence and reuse words", {
            "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
            "licence_row": lic.get(src[0]["licence_key"], "MISSING"),
            "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
            "site_reuse_words": words,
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
        annotate("notice", "sw_statistics trial cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                           "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
