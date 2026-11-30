"""Dev trial of #2922 (gus_psr2020: part 1 and the 'Raport z wyników' annex) on the final code: Landing and Bronze of
the three declared workbooks into zz_dev_psr_annex/ (both buckets) and namespace zz_dev_psr_annex, each twice; the
branch's Silver SQL and its tests (unique, not_null, accepted_values, completeness); main's Silver and build stage
(dev/psr_main_*.sql) on the same Bronze against the branch's rows for the tables main has; the branch's macro
gus_table_values against main's copy (dev/gus_tables_main.sql) on the production Bronze of every model that uses it
(read-only; rows must be identical); the Gold build stage with the TERYT names (silver.teryt_terc, read-only):
grain by series_key x date_key, geography, units, KPI patterns and bounds; spot values for Poland. Everything written
is removed at the end (finally). Never merged."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import re
import sys
import traceback

import duckdb
import jinja2
import yaml

from ingestion.common import bronze_files as bf
from ingestion.common import bulk_bronze, gus_publications, report
from ingestion.common.r2 import catalog, req, s3
from ingestion.to_bronze import gus_psr2020 as bronze
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "gus_psr2020"
SCRATCH = "zz_dev_psr_annex"
LAND = f"{SCRATCH}/01_landing"
COUNT = {"n": 0}
OLD_TABLES = "('farms', 'land', 'average_area', 'livestock')"
MODELS = {
    "gus_culture": "gus_culture_tables",
    "gus_culture_participation": "gus_culture_participation_tables",
    "gus_health": "gus_health_tables",
    "gus_nsp2021": "gus_nsp2021_tables",
    "gus_tourism": "gus_tourism_tables",
    "mrpips_social_assistance": "mrpips_social_assistance_tables",
}


def note(level: str, title: str, data) -> None:
    COUNT["n"] += 1
    msg = json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":"))[:3900]
    if COUNT["n"] > 10 or not os.environ.get("GITHUB_ACTIONS"):
        print(f"{level} | {title} | {msg}", flush=True)
        return
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{msg}", flush=True)


def quiet(level, title, payload=None, *args, **kwargs):
    print(f"ANNOTATION {level} | {title} | {json.dumps(payload, default=str, ensure_ascii=False)[:2000]}", flush=True)


def render(path: Path, tables: dict[str, str], gus_tables: str | None = None) -> str:
    text = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text()
    text += gus_tables or (ROOT / "warehouse/macros/gus_tables.sql").read_text()
    text += re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    env = jinja2.Environment(extensions=["jinja2.ext.do"])
    return env.from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def seed(name: str) -> list[dict]:
    out = []
    for path in sorted((ROOT / f"warehouse/seed_rows/{name}").glob("*.csv")):
        out += list(csv.DictReader(open(path, encoding="utf-8")))
    return out


def table_or_none(cat, ident):
    from pyiceberg.exceptions import NoSuchTableError

    try:
        return cat.load_table(ident).scan().to_arrow()
    except NoSuchTableError:
        return None


def landed(client, bucket) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def main(argv) -> int:  # noqa: C901
    client = s3()
    land_bucket = req("STORAGE_LANDING_BUCKET_NAME")
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    n = lambda q: con.sql(q).fetchall()[0][0]  # noqa: E731
    report.annotate = bulk_bronze.annotate = bulk_file.annotate = quiet
    rc = 1
    try:
        entities = [s["entity"] for s in bulk_file.declaration(SOURCE)]
        states, codes = [], []
        for attempt in (1, 2):
            print(f"\n##### landing extract {attempt}", flush=True)
            codes.append(bulk_file.main(SOURCE, "load", landing_root=LAND, pause_seconds=3))
            states.append(landed(client, land_bucket))
        verify = bulk_file.main(SOURCE, "verify", landing_root=LAND)
        data = [(k, s) for k, s in states[0] if not k.endswith(".json")]
        landing = {"exit": codes, "verify_exit": verify, "files": len(data), "bytes": sum(s for _, s in data),
                   "entities": entities, "second_run_unchanged": states[0] == states[1]}

        snaps = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            bronze.bronze_load(entities, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, f"{SOURCE}_cells")).current_snapshot()
            snaps.append(snap.snapshot_id if snap else None)
        cells = cat.load_table((SCRATCH, f"{SOURCE}_cells")).scan().to_arrow()
        rejected = table_or_none(cat, (SCRATCH, f"{SOURCE}_rejected_files"))
        rejected = [] if rejected is None else rejected.to_pylist()
        con.register("trial_cells", cells)
        bronze_stats = {
            "rows": cells.num_rows,
            "per_entity": n("select string_agg(entity || ':' || c || ' cells/' || s || ' sheets', ' ' order by entity) "
                            "from (select entity, count(*) c, count(distinct sheet_name) s from trial_cells group by 1)"),
            "cell_types": n("select string_agg(cell_type || '=' || c, ' ') from (select cell_type, count(*) c "
                            "from trial_cells group by 1)"),
            "dup_cells": n("select count(*) from (select 1 from trial_cells group by raw_sha256, member, sheet_name, "
                           "row_number, column_number having count(*) > 1)"),
            "rejected": [(r.get("entity"), str(r.get("reason") or r.get("error"))[:100]) for r in rejected],
            "second_run_unchanged": snaps[0] == snaps[1],
        }
        ok_lb = landing["second_run_unchanged"] and not verify and not any(codes) and bronze_stats["second_run_unchanged"] \
            and not rejected and not bronze_stats["dup_cells"]
        note("notice" if ok_lb else "error", "psr trial landing and bronze", {"landing": landing, "bronze": bronze_stats})

        # Silver and its tests
        silver_sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SOURCE}_tables.sql", {f"{SOURCE}_cells": "trial_cells"})
        con.sql("create table s as " + silver_sql)
        con.sql("create table s2 as " + silver_sql)
        spec = yaml.safe_load((ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml").read_text())["models"][0]
        fails = {"unique": n("select count(*) from (select 1 from s group by table_code, measure_code, area_name, "
                             "group_code, period_year having count(*) > 1)")}
        for column in spec["columns"]:
            for test in column["tests"]:
                if test == "not_null":
                    fails[f"not_null {column['name']}"] = n(f"select count(*) from s where {column['name']} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    con.execute("create or replace temp table allowed as select unnest(?) as v",
                                [test["accepted_values"]["arguments"]["values"]])
                    fails[f"accepted_values {column['name']}"] = n(
                        f"select count(*) from s where {column['name']} not in (select v from allowed)")
        complete = render(ROOT / f"warehouse/tests/{SOURCE}_tables_complete.sql", {f"{SOURCE}_tables": "s"})
        complete_rows = con.sql(f"select * from ({complete}) limit 12").fetchall()
        fails["complete"] = len(complete_rows)
        # main's Silver (and macro) on the same Bronze: its rows must be the branch's rows of the old tables
        con.sql("create table s_main as " + render(ROOT / "dev/psr_main_silver.sql", {f"{SOURCE}_cells": "trial_cells"},
                                                   (ROOT / "dev/gus_tables_main.sql").read_text()))
        cols = ("table_code, measure_code, unit_code, area_name, group_code, period_year, entity, sheet_name, row_number, "
                "column_number, value_text, value, cell_status")
        silver = {
            "rows": n("select count(*) from s"),
            "rebuild_same": n("select count(*) from (select * from s except all select * from s2)") == 0,
            "tests": len(fails), "failures": {k: v for k, v in fails.items() if v} or "none",
            "complete_rows": [list(map(str, r)) for r in complete_rows],
            "per_table": n("select string_agg(table_code || ' ' || c || ' (' || e || ')', ', ' order by table_code) from "
                           "(select table_code, count(*) c, string_agg(distinct entity, '+') e from s group by 1)"),
            "status": n("select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from s group by 1)"),
            "zero_values": n("select count(*) from s where value = 0"),
            "no_value": n("select count(*) from s where value is null"),
            "main_rows": n("select count(*) from s_main"),
            "main_vs_branch_old_tables": n(
                f"select (select count(*) from (select {cols} from s_main except all select {cols} from s "
                f"where table_code in {OLD_TABLES})) + (select count(*) from (select {cols} from s where table_code in "
                f"{OLD_TABLES} except all select {cols} from s_main))"),
        }
        silver_ok = not any(fails.values()) and silver["rebuild_same"] and not silver["main_vs_branch_old_tables"]
        note("notice" if silver_ok else "error", "psr trial silver", silver)
        headers = con.sql("""select table_code || ' ' || group_code || ': ' || string_agg(distinct
                left(regexp_replace(header_path, '\\s+', ' ', 'g'), 48), ' / ') || case when count(distinct column_number)
                > 1 then ' [COLUMNS ' || count(distinct column_number) || ']' else '' end
            from s where table_code like 'report_%'
            group by table_code, group_code order by (count(distinct column_number) > 1) desc,
                table_code = 'report_household_income' desc, table_code, group_code""").fetchall()
        income = con.sql("""select distinct group_code || ': ' || header_path from s
            where table_code = 'report_household_income' order by 1""").fetchall()
        note("notice", "psr trial silver header paths", {"household_income": [r[0] for r in income],
                                                          "others": [h[0] for h in headers if "household" not in h[0]]})

        # the macro change: main's macro and the branch's give the same rows for every model that uses it
        main_macro = (ROOT / "dev/gus_tables_main.sql").read_text()
        regress = {}
        for source, model in {**MODELS, SOURCE: None}.items():
            table = cells if source == SOURCE else table_or_none(cat, ("bronze", f"{source}_cells"))
            if table is None:
                regress[source] = "no production Bronze table"
                continue
            con.register(f"b_{source}", table)
            path = ROOT / "dev/psr_main_silver.sql" if source == SOURCE else \
                ROOT / f"warehouse/models/silver/{source}/{model}.sql"
            con.sql(f"create or replace table o as {render(path, {f'{source}_cells': f'b_{source}'}, main_macro)}")
            con.sql(f"create or replace table w as {render(path, {f'{source}_cells': f'b_{source}'})}")
            regress[source] = {
                "bronze": table.num_rows, "main": n("select count(*) from o"), "branch": n("select count(*) from w"),
                "diff": n("select (select count(*) from (select * from o except all select * from w)) + "
                          "(select count(*) from (select * from w except all select * from o))")}
        regress_ok = all(v["diff"] == 0 and v["main"] == v["branch"] for v in regress.values() if isinstance(v, dict))
        note("notice" if regress_ok else "error", "psr trial macro regression", regress)

        # Gold build stage
        terc = cat.load_table(("silver", "teryt_terc")).scan(selected_fields=("terc_code", "name_pl", "unit_level")).to_arrow()
        con.register("terc", terc)
        con.sql(f"""create table geo as select '{SOURCE}' as source_system, lower(name_pl) as source_code,
            'TERC:' || terc_code as geography_key from terc where unit_level = 'wojewodztwo'
            union all select '{SOURCE}', 'polska', 'PL'""")
        con.sql("create table g as " + render(ROOT / f"warehouse/models/gold/poc_build_{SOURCE}.sql",
                                              {f"{SOURCE}_tables": "s", "poc_map_geography": "geo"}))
        con.sql("create table g_main as " + render(ROOT / "dev/psr_main_build.sql",
                                                   {f"{SOURCE}_tables": "s_main", "poc_map_geography": "geo"}))
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gcols = ("source_system, block_id, block_name, measure_key, measure_name, measure_codes, unit_code, unit_name, "
                 "geography_source_code, geography_key, frequency, date_key, period_label, breakdown_json, sex_code, "
                 "is_total, value, observation_status_key")
        unit_codes = {r["unit_code"] for r in seed("unit_map") if r["source_system"] == SOURCE}
        units = {r["unit_key"] for r in seed("unit")}
        decimals = {r["unit_key"] for r in seed("unit_decimals")}
        names = {r["measure_key"] for r in seed("measure_name")}
        bounds = {b[0]: b for b in re.findall(r"\['(\w+)', '([^']+)', '([^']+)', '([^']+)'\]",
                                               (ROOT / f"warehouse/macros/value_range/{SOURCE}.sql").read_text())}
        kpis = {}
        for k in [r for r in seed("kpi_measure") if r["source_system"] == SOURCE]:
            _, _, lo, hi = bounds[k["kpi_key"]]
            p = k["measure_key_pattern"]
            kpis[k["kpi_key"]] = {
                "rows": n(f"select count(*) from g where measure_key like '{p}'"),
                "total_rows": n(f"select count(*) from g where measure_key like '{p}' and is_total"),
                "max_per_area_period": n(f"select max(c) from (select count(*) c from g where measure_key like '{p}' "
                                         f"and is_total group by geography_key, date_key)"),
                "outside": n(f"select count(*) from g where measure_key like '{p}' and (value < {lo} or value > {hi})")}
        v2 = [r for r in seed("kpi_v2_map") if r["source_key"] == SOURCE]
        measures = {r[0] for r in con.sql("select distinct measure_key from g").fetchall()}
        gold = {
            "rows": n("select count(*) from g"),
            "silver_rows_with_value": n("select count(*) from s where value is not null"),
            "per_block": n("select string_agg(block_id || ' ' || c || ' rows/' || m || ' measures/' || se || ' series', "
                           "', ' order by block_id) from (select block_id, count(*) c, count(distinct measure_key) m, "
                           f"count(distinct {series}) se from g group by 1)"),
            "null_block": n("select count(*) from g where block_id is null or measure_key is null"),
            "dup_series_date": n(f"select count(*) from (select 1 from g group by {series}, date_key having count(*) > 1)"),
            "freq_per_measure_max": n("select max(c) from (select count(distinct frequency) c from g group by measure_key)"),
            "unmatched_geo": n("select count(*) from g where geography_key = '_X'"),
            "geographies": n("select count(distinct geography_key) from g"),
            "dates": n("select string_agg(distinct cast(date_key as varchar), ',') from g"),
            "null_names": n("select count(*) from g where measure_name is null or unit_name is null"),
            "status": n("select string_agg(observation_status_key || '=' || c, ' ') from (select observation_status_key, "
                        "count(*) c from g group by 1)"),
            "unmapped_units": sorted({r[0] for r in con.sql("select distinct unit_code from g").fetchall()} - unit_codes),
            "units_without_row_or_decimals": sorted({r["unit_key"] for r in seed("unit_map")
                                                     if r["source_system"] == SOURCE} - (units & decimals)),
            "new_measures_without_name": sorted(m for m in measures if m not in names and (
                "agricultural_census_report" in m or "area_group" in m)),
            "main_rows": n("select count(*) from g_main"),
            "main_vs_branch": n(f"select (select count(*) from (select {gcols} from g_main except all select {gcols} "
                                f"from g)) + (select count(*) from (select {gcols} from g where measure_key in (select "
                                f"measure_key from g_main) except all select {gcols} from g_main))"),
            "kpi": kpis,
            "v2_patterns_rows": {r["v2_key"]: n(f"select count(*) from g where measure_key like '{r['measure_key_pattern']}'")
                                 for r in v2},
        }
        gold_ok = not gold["dup_series_date"] and not gold["unmatched_geo"] and not gold["unmapped_units"] \
            and not gold["main_vs_branch"] and gold["freq_per_measure_max"] == 1 and not gold["null_names"] \
            and not gold["null_block"] and gold["rows"] == gold["silver_rows_with_value"] \
            and not gold["units_without_row_or_decimals"] and not gold["new_measures_without_name"] \
            and all(not v["outside"] and v["rows"] and v["max_per_area_period"] == 1 for v in kpis.values())
        note("notice" if gold_ok else "error", "psr trial gold", gold)
        spot = con.sql("""select measure_codes || case when is_total then '' else '{' || regexp_replace(breakdown_json, '[{}"]', '', 'g') || '}' end
                || ' ' || unit_code || ' ' || period_label || '=' || value
            from g where geography_key = 'PL' and (is_total or breakdown_json like '%cattle%' or breakdown_json like
                '%pigs%' or breakdown_json like '%tractors%' or breakdown_json like '%nitrogen%' or breakdown_json like
                '%agricultural_activity%' or breakdown_json like '%"sown"%' or breakdown_json like '%"le_1"%')
            order by block_id, measure_codes, breakdown_json, period_label""").fetchall()
        voiv = con.sql("""select geography_source_code || ' ' || measure_codes || ' ' || regexp_replace(
                breakdown_json, '[{}"]', '', 'g') || ' ' || period_label || '=' || value
            from g where geography_source_code in ('mazowieckie', 'wielkopolskie') and block_id = 'agricultural_census_report'
                and (breakdown_json in ('{}', '{"animal":"pigs"}', '{"land_use":"agricultural_land"}'))
            order by 1""").fetchall()
        consistency = {
            "farms_part1_total_vs_part2_PL": n("""select string_agg(a.period_label || ':' || a.value || '/' || b.value, ' ')
                from g a join g b on a.date_key = b.date_key and b.geography_key = 'PL' and b.measure_codes = 'farms'
                where a.measure_codes = 'farms_area_group' and a.is_total"""),
            "area_group_sum_vs_total": n("""select string_agg(period_label || ':' || s || '/' || t, ' ') from (
                select period_label, sum(value) filter (where breakdown_json not like '%gt_1%' and not is_total) s,
                sum(value) filter (where is_total) t from g where measure_codes = 'farms_area_group' group by 1)"""),
            "voiv_sum_vs_PL_report_holdings": n("""select string_agg(period_label || ':' || s || '/' || p, ' ') from (
                select period_label, sum(value) filter (where geography_key <> 'PL') s,
                sum(value) filter (where geography_key = 'PL') p from g
                where block_id = 'agricultural_census_report' and measure_codes = 'holdings' and is_total group by 1)"""),
        }
        note("notice", "psr trial spot values (Poland)", {"poland": [r[0] for r in spot][:70], "consistency": consistency})
        note("notice", "psr trial spot values (voivodeships)", [r[0] for r in voiv])
        rc = 0 if ok_lb and silver_ok and regress_ok and gold_ok else 1
    except Exception:
        note("error", "psr trial exception", traceback.format_exc()[-3500:])
        raise
    finally:
        report.annotate = bulk_bronze.annotate = bulk_file.annotate = note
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
        except Exception as exc:  # report, do not hide
            print("drop failed", exc)
        left = sum(len(p.get("Contents", [])) for b in (land_bucket, req("STORAGE_LAKEHOUSE_BUCKET_NAME"))
                   for p in client.get_paginator("list_objects_v2").paginate(Bucket=b, Prefix=f"{SCRATCH}/"))
        note("notice" if not left else "error", "psr trial cleanup",
             {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left, "exit": rc})
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
