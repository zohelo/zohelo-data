"""Dev trial of cez_open_data with PLS-038 (#3478) on the branch's code: Landing and Bronze into zz_dev_cez/ (both buckets)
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
SCRATCH = "zz_dev_cez_covid"
LAND = f"{SCRATCH}/01_landing"
SV, SP, GM = "cez_vaccinations", "cez_prescriptions", "poc_build_cez_open_data"
SC, SG = "cez_covid_daily", "cez_vaccination_coverage"
ROWS, WIDE = "cez_open_data_rows", "cez_open_data_wide_rows"
SILVER = (SV, SP, SC, SG)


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
        ok = not any(codes) and len(held) == 9 and states[0] == states[1]
        annotate("notice" if ok else "error", "cez_open_data trial landing", landing_stats)
        if not held:
            return 1

        snapshots = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            quiet(bronze.load, 30, landing_root=LAND, namespace=SCRATCH)
            snaps = []
            for t in (ROWS, WIDE):
                snap = cat.load_table((SCRATCH, t)).current_snapshot()
                snaps.append(snap.snapshot_id if snap else None)
            snapshots.append(tuple(snaps))
        rows = cat.load_table((SCRATCH, ROWS)).scan().to_arrow()
        wide = cat.load_table((SCRATCH, WIDE)).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        con.register("b", rows)
        con.register("w", wide)
        bronze_stats = {
            "rows": rows.num_rows,
            "wide_rows": wide.num_rows,
            "per_entity": n("select string_agg(entity || '=' || c, ' ' order by entity) from (select entity, count(*) c "
                            "from b group by 1 union all select entity, count(*) from w group by 1)"),
            "wide_members": n("select string_agg(entity || '=' || c, ' ') from (select entity, count(distinct member) c "
                              "from w group by 1)"),
            "member_days_twice": n("select count(*) from (select entity, left(member, 8) from w where entity like "
                                   "'%archive' group by all having count(distinct member) > 1)"),
            "gov_members": n("select string_agg(distinct entity || ':' || member, ' ') from w where member like '%_gov_%'"),
            "null_cols_by_layout": n("select string_agg(entity || ' ' || k || '=' || c, '; ') from (select entity, "
                                     "(col_9 is null)::int || (col_16 is null)::int || (col_8 is null)::int k, "
                                     "count(distinct member) c from w where entity like '%archive' group by all)"),
            "empty_fields_archive": n("select string_agg(entity || '=' || c, ' ') from (select entity, count(*) c from w "
                                      "where entity like '%archive' and '' in (trim(col_3), trim(col_5), trim(col_6), "
                                      "trim(col_7)) group by 1)"),
            "files": n("select (select count(distinct raw_sha256) from b) + (select count(distinct raw_sha256) from w)"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "cez_open_data trial bronze",
                 bronze_stats)

        for model in SILVER:
            con.sql(f"create table {model} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{model}.sql",
                                                       {ROWS: "b", WIDE: "w"}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        found = {}
        for model in SILVER:
            found[model] = run_test(con, ROOT / f"warehouse/tests/{model}_complete.sql", {model: model})
            failures[f"{model} complete"] = len(found[model])
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql",
                           {ROWS: "b", WIDE: "w", **{m: m for m in SILVER}})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": {m: n(f"select count(*) from {m}") for m in SILVER},
            "covid_per_entity": n(f"select string_agg(entity || '=' || c || ' ' || lo || '..' || hi, '; ') from ("
                                  f"select entity, count(*) c, min(report_date) lo, max(report_date) hi from {SC} "
                                  f"group by 1)"),
            "covid_null_cases_deaths": n(f"select string_agg(entity || '=' || a || '/' || b, ' ') from (select entity, "
                                         f"count(*) filter (where cases is null) a, count(*) filter (where deaths is null) "
                                         f"b from {SC} group by 1)"),
            "record_date_not_day_before": n(f"select count(*) filter (where record_date <> report_date - 1) || ' of ' "
                                            f"|| count(record_date) from {SC}"),
            "zero_cases_deaths": n(f"select (select count(*) from {SC} where cases = 0) || '/' || "
                                   f"(select count(*) from {SC} where deaths = 0)"),
            "pl_rows_differ_pow_vs_woj": n(f"select count(*) from {SC} p join {SC} v on p.report_date = v.report_date and "
                                           f"p.area_code = 'PL' and v.area_code = 'PL' and p.entity = "
                                           f"'covid_powiat_archive' and v.entity = 'covid_voivodeship_archive' where "
                                           f"p.cases is distinct from v.cases or p.deaths is distinct from v.deaths"),
            "coverage": n(f"select count(distinct gmina_code) || ' gminas, ' || min(snapshot_date) || ', status ' || "
                          f"string_agg(distinct value_status, ',') from {SG}"),
            "coverage_padded": n(f"select count(distinct gmina_code) from {SG} where gmina_code like '0%'"),
            "complete_fail": {m: [list(map(str, r)) for r in v[:5]] for m, v in found.items() if v},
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
                                                  {**{m: m for m in SILVER}, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "per_block": n(f"select string_agg(block_id || '=' || c, ' ') from (select block_id, count(*) c from {GM} "
                           f"group by 1)"),
            "covid_per_measure": n(f"select string_agg(measure_codes || ' ' || frequency || '=' || c || ' ' || lo || '..' "
                                   f"|| hi, '; ') from (select measure_codes, frequency, count(*) c, min(date_key) lo, "
                                   f"max(date_key) hi from {GM} where block_id = 'covid' group by all order by 1)"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key "
                                 f"having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c "
                                             f"from {GM} group by 1)"),
            "map_dup_codes": n("select count(*) from (select source_code from poc_map_geography group by 1 "
                               "having count(*) > 1)"),
            "gminas_matched_by_6_digits_other_type": n(
                f"select count(distinct o.geography_source_code) from {GM} o join poc_map_geography m on m.source_code "
                f"= 'g' || left(o.geography_source_code, 6) join geo on geo.geography_key = m.geography_key where "
                f"length(o.geography_source_code) = 7 and geo.terc_code <> o.geography_source_code"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "unmatched_codes": n(f"select string_agg(geography_source_code || '=' || c, ' ') from (select "
                                 f"geography_source_code, count(*) c from {GM} where geography_key = '_X' group by 1 "
                                 f"order by 2 desc limit 15)"),
            "covid_geo_levels": n(f"select string_agg(l || '=' || c, ' ') from (select length(geography_source_code) l, "
                                  f"count(distinct geography_source_code) c from {GM} where block_id = 'covid' group by 1)"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "zero_by_measure": n(f"select string_agg(measure_codes || '=' || c, ' ') from (select measure_codes, "
                                 f"count(*) c from {GM} where value = 0 group by 1)"),
            "max_by_covid_measure": n(f"select string_agg(measure_codes || '=' || m, ' ') from (select measure_codes, "
                                      f"max(value) m from {GM} where block_id = 'covid' group by 1)"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
        annotate("error" if bad else "notice", "cez_open_data trial gold", gold_stats)
        spot = {
            "pl_cases_peak": n(f"select period_label || '=' || value::bigint from {GM} where measure_codes = "
                               f"'covid_cases' and geography_source_code = 'PL' order by value desc limit 1"),
            "pl_deaths_peak": n(f"select period_label || '=' || value::bigint from {GM} where measure_codes = "
                                f"'covid_deaths' and geography_source_code = 'PL' order by value desc limit 1"),
            "pl_cases_2020_11_23_24": n(f"select string_agg(period_label || '=' || value::bigint, ' ' order by date_key) "
                                        f"from {GM} where measure_codes = 'covid_cases' and geography_source_code = 'PL' "
                                        f"and date_key between date '2020-11-22' and date '2020-11-25'"),
            "pl_cases_sum_2021_04": n(f"select sum(value)::bigint from {GM} where measure_codes = 'covid_cases' and "
                                      f"geography_source_code = 'PL' and period_label like '2021-04%'"),
            "woj_sum_vs_pl_2021_04": n(f"select sum(value)::bigint from {GM} where measure_codes = 'covid_cases' and "
                                       f"regexp_full_match(geography_source_code, '[0-9]{{2}}') and period_label like '2021-04%'"),
            "pow_sum_2021_04": n(f"select sum(value)::bigint from {GM} where measure_codes = 'covid_cases' and "
                                 f"length(geography_source_code) = 4 and period_label like '2021-04%'"),
            "warszawa_1465_2021_03_26": n(f"select string_agg(measure_codes || '=' || value::bigint, ' ') from {GM} "
                                          f"where geography_source_code = '1465' and period_label = '2021-03-26'"),
            "pl_deaths_total": n(f"select sum(value)::bigint from {GM} where measure_codes = 'covid_deaths' and "
                                 f"geography_source_code = 'PL'"),
            "warszawa_gmina_1465011": n(f"select string_agg(measure_codes || '=' || value, ' ') from {GM} where "
                                        f"geography_source_code = '1465011' and breakdown_json = '{{}}'"),
            "full_share_min_max": n(f"select min(value) || '..' || max(value) from {GM} where measure_codes = "
                                    f"'full_share'"),
            "mazowieckie_02_or_14_key": n(f"select string_agg(distinct geography_source_code || '>' || geography_key, ' ') "
                                          f"from {GM} where geography_source_code in ('14', 'MAZOWIECKIE')"),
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
