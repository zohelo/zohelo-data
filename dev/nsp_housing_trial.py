"""Dev trial of #2921 (gus_nsp2021 housing workbook) on the final code: Landing and Bronze of the three declared
workbooks into zz_dev_nsp_housing/ (both buckets) and namespace zz_dev_nsp_housing, each twice; the branch's Silver SQL
and its tests (unique, not_null, accepted_values, completeness), compared with production silver.gus_nsp2021_tables
(read-only); the branch's macro gus_table_values against main's copy (dev/gus_tables_main.sql) on the production Bronze
of every model that uses it (rows must be identical); the Gold build stage with the TERYT names (silver.teryt_terc,
read-only), compared with production gold.build_gus_nsp2021 for the existing block; KPI patterns, bounds and unit_map
rows. Everything written is removed at the end (finally). Deleted before merge."""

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
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "gus_nsp2021"
SCRATCH = "zz_dev_nsp_housing"
LAND = f"{SCRATCH}/01_landing"
COUNT = {"n": 0}
MODELS = {
    "gus_culture": "gus_culture_tables",
    "gus_culture_participation": "gus_culture_participation_tables",
    "gus_health": "gus_health_tables",
    "gus_nsp2021": "gus_nsp2021_tables",
    "gus_psr2020": "gus_psr2020_tables",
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


def macros(gus_tables: str) -> str:
    return (ROOT / "warehouse/macros/xlsx_cells.sql").read_text() + gus_tables


def render(path: Path, tables: dict[str, str], gus_tables: str | None = None) -> str:
    text = macros(gus_tables or (ROOT / "warehouse/macros/gus_tables.sql").read_text())
    text += re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    env = jinja2.Environment(extensions=["jinja2.ext.do"])
    return env.from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def seed(name: str) -> list[dict]:
    out = []
    for path in sorted((ROOT / f"warehouse/seed_rows/{name}").glob("*.csv")):
        out += list(csv.DictReader(open(path, encoding="utf-8")))
    return out


def table_or_empty(cat, ident, like=None):
    """A production table as Arrow, or None when it does not exist yet (gus_nsp2021 has not had its first scheduled run)."""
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


def main(argv) -> int:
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
            codes.append(bulk_file.main(SOURCE, "load", landing_root=LAND, pause_seconds=2))
            states.append(landed(client, land_bucket))
        verify = bulk_file.main(SOURCE, "verify", landing_root=LAND)
        data = [(k, s) for k, s in states[0] if not k.endswith(".json")]
        landing = {"exit": codes, "verify_exit": verify, "files": len(data), "bytes": sum(s for _, s in data),
                   "entities": entities, "second_run_unchanged": states[0] == states[1]}

        snaps = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            gus_publications.bronze_load(SOURCE, entities, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, f"{SOURCE}_cells")).current_snapshot()
            snaps.append(snap.snapshot_id if snap else None)
        cells = cat.load_table((SCRATCH, f"{SOURCE}_cells")).scan().to_arrow()
        try:
            rejected = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().to_pylist()
        except Exception:  # the table exists only after a rejection
            rejected = []
        con.register("trial_cells", cells)
        bronze = {"rows": cells.num_rows,
                  "per_entity": n("select string_agg(entity || ':' || c, ' ' order by entity) from (select entity, count(*) c from trial_cells group by 1)"),
                  "rejected": [(r.get("entity"), str(r.get("reason") or r.get("error"))[:100]) for r in rejected],
                  "second_run_unchanged": snaps[0] == snaps[1]}
        note("notice" if landing["second_run_unchanged"] and not verify and bronze["second_run_unchanged"] and not rejected else "error",
             "nsp trial landing and bronze", {"landing": landing, "bronze": bronze})

        # Silver and its tests
        silver_sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SOURCE}_tables.sql", {f"{SOURCE}_cells": "trial_cells"})
        con.sql("create table s as " + silver_sql)
        con.sql("create table s2 as " + silver_sql)
        spec = yaml.safe_load((ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml").read_text())["models"][0]
        fails = {"unique": n("select count(*) from (select 1 from s group by table_code, measure_code, area_name, group_code, period_year having count(*) > 1)")}
        for column in spec["columns"]:
            for test in column["tests"]:
                if test == "not_null":
                    fails[f"not_null {column['name']}"] = n(f"select count(*) from s where {column['name']} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    con.execute("create or replace temp table allowed as select unnest(?) as v", [test["accepted_values"]["arguments"]["values"]])
                    fails[f"accepted_values {column['name']}"] = n(f"select count(*) from s where {column['name']} not in (select v from allowed)")
        complete = render(ROOT / f"warehouse/tests/{SOURCE}_tables_complete.sql", {f"{SOURCE}_tables": "s"})
        fails["complete"] = n(f"select count(*) from ({complete})")
        prod_silver = table_or_empty(cat, ("silver", f"{SOURCE}_tables"))
        con.sql("create table prod_silver as select * from s limit 0") if prod_silver is None else con.register("prod_silver", prod_silver)
        keys = "table_code, measure_code, unit_code, area_name, group_code, period_year, value, cell_status"
        silver = {
            "rows": n("select count(*) from s"),
            "rebuild_same": n("select count(*) from (select * from s except all select * from s2)") == 0,
            "tests": len(fails), "failures": {k: v for k, v in fails.items() if v} or "none",
            "per_table": n("select string_agg(table_code || ' ' || c, ', ') from (select table_code, count(*) c from s group by 1 order by 1)"),
            "status": n("select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from s group by 1)"),
            "zero_values": n("select count(*) from s where value = 0"),
            "prod_rows": None if prod_silver is None else prod_silver.num_rows,
            "prod_not_in_branch": n(f"select count(*) from (select {keys} from prod_silver except all select {keys} from s)"),
            "branch_old_tables_not_in_prod": None if prod_silver is None else n(f"select count(*) from (select {keys} from s where table_code in ('population', 'labour') except all select {keys} from prod_silver)"),
            "housing_rows_by_area_row": n("select string_agg(distinct table_code || ':' || sheet_name, ', ') from s where table_code in ('dwellings', 'housing')"),
        }
        silver_ok = not any(fails.values()) and silver["rebuild_same"] and not silver["prod_not_in_branch"] and not (silver["branch_old_tables_not_in_prod"] or 0)
        note("notice" if silver_ok else "error", "nsp trial silver", silver)

        # the macro change: main's macro and the branch's macro give the same rows for every model that uses it
        main_macro = (ROOT / "dev/gus_tables_main.sql").read_text()
        regress = {}
        for source, model in MODELS.items():
            table = cells if source == SOURCE else table_or_empty(cat, ("bronze", f"{source}_cells"))
            if table is None:
                regress[source] = "no production Bronze table"
                continue
            con.register(f"b_{source}", table)
            path = ROOT / f"warehouse/models/silver/{source}/{model}.sql"
            old = render(path, {f"{source}_cells": f"b_{source}"}, main_macro) if source != SOURCE else None
            if source == SOURCE:  # main's model text: the population and labour specs only
                text = path.read_text()
                text = text[: text.index("{% set housing")] + "select * from ({{ gus_table_values(source('gus_nsp2021', 'gus_nsp2021_cells'), specs) }})"
                (ROOT / "dev/_nsp_main_model.sql").write_text(text)
                old = render(ROOT / "dev/_nsp_main_model.sql", {f"{source}_cells": f"b_{source}"}, main_macro)
                text_new = text  # same specs with the branch macro
                (ROOT / "dev/_nsp_new_model.sql").write_text(text_new)
                new = render(ROOT / "dev/_nsp_new_model.sql", {f"{source}_cells": f"b_{source}"})
            else:
                new = render(path, {f"{source}_cells": f"b_{source}"})
            con.sql(f"create or replace table o as {old}")
            con.sql(f"create or replace table w as {new}")
            regress[source] = {"bronze": table.num_rows, "main": n("select count(*) from o"), "branch": n("select count(*) from w"),
                               "diff": n("select (select count(*) from (select * from o except all select * from w)) + (select count(*) from (select * from w except all select * from o))")}
            del table
        regress_ok = all(v["diff"] == 0 and v["main"] == v["branch"] for v in regress.values() if isinstance(v, dict))
        note("notice" if regress_ok else "error", "nsp trial macro regression", regress)

        # Gold build stage
        terc = cat.load_table(("silver", "teryt_terc")).scan(selected_fields=("terc_code", "name_pl", "unit_level")).to_arrow()
        con.register("terc", terc)
        con.sql(f"""create table geo as select '{SOURCE}' as source_system, lower(name_pl) as source_code, 'TERC:' || terc_code as geography_key
            from terc where unit_level = 'wojewodztwo' union all select '{SOURCE}', 'polska', 'PL'""")
        con.sql("create table g as " + render(ROOT / f"warehouse/models/gold/poc_build_{SOURCE}.sql", {f"{SOURCE}_tables": "s", "poc_map_geography": "geo"}))
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        prod_gold = table_or_empty(cat, ("gold", f"build_{SOURCE}"))
        con.sql("create table prod_gold as select * from g limit 0") if prod_gold is None else con.register("prod_gold", prod_gold)
        gcols = "measure_key, geography_key, frequency, date_key, breakdown_json, value, unit_code, observation_status_key"
        unit_codes = {r["unit_code"] for r in seed("unit_map") if r["source_system"] == SOURCE}
        units = {r["unit_key"] for r in seed("unit")}
        kpis = {}
        bounds = {b[0]: b for b in re.findall(r"\['(\w+)', '([^']+)', '([^']+)', '([^']+)'\]", (ROOT / f"warehouse/macros/value_range/{SOURCE}.sql").read_text())}
        for k in [r for r in seed("kpi_measure") if r["source_system"] == SOURCE]:
            _, _, lo, hi = bounds[k["kpi_key"]]
            p = k["measure_key_pattern"]
            kpis[k["kpi_key"]] = {"rows": n(f"select count(*) from g where measure_key like '{p}'"),
                                  "outside": n(f"select count(*) from g where measure_key like '{p}' and (value < {lo} or value > {hi})"),
                                  "range": n(f"select min(value) || '..' || max(value) from g where measure_key like '{p}'")}
        v2 = [r for r in seed("kpi_v2_map") if r["source_key"] == SOURCE]
        gold = {
            "rows": n("select count(*) from g"),
            "per_block": n("select string_agg(block_id || ' ' || c || ' rows ' || m || ' measures', ', ') from (select block_id, count(*) c, count(distinct measure_key) m from g group by 1 order by 1)"),
            "dup_series_date": n(f"select count(*) from (select 1 from g group by {series}, date_key having count(*) > 1)"),
            "freq_per_measure_max": n("select max(c) from (select count(distinct frequency) c from g group by measure_key)"),
            "unmatched_geo": n("select count(*) from g where geography_key = '_X'"),
            "geographies": n("select count(distinct geography_key) from g"),
            "dates": n("select string_agg(distinct cast(date_key as varchar), ',') from g"),
            "null_names": n("select count(*) from g where measure_name is null or unit_name is null"),
            "unmapped_units": sorted({r[0] for r in con.sql("select distinct unit_code from g").fetchall()} - unit_codes),
            "unit_map_targets_missing": sorted({r["unit_key"] for r in seed("unit_map") if r["source_system"] == SOURCE} - units),
            "prod_rows": None if prod_gold is None else prod_gold.num_rows,
            "prod_not_in_branch": n(f"select count(*) from (select {gcols} from prod_gold except all select {gcols} from g)"),
            "new_rows": n(f"select count(*) from (select {gcols} from g except all select {gcols} from prod_gold)"),
            "kpi": kpis,
            "v2_patterns_rows": {r["v2_key"]: n(f"select count(*) from g where measure_key like '{r['measure_key_pattern']}'") for r in v2},
        }
        gold_ok = not gold["dup_series_date"] and not gold["unmatched_geo"] and not gold["unmapped_units"] and not gold["prod_not_in_branch"] \
            and gold["freq_per_measure_max"] == 1 and not gold["null_names"] and all(not v["outside"] and v["rows"] for v in kpis.values())
        note("notice" if gold_ok else "error", "nsp trial gold", gold)
        spot = n("""select string_agg(measure_codes || ' ' || period_label || '=' || value, '; ' order by measure_codes, period_label)
            from g where geography_key = 'PL' and block_id = 'housing_2021'""")
        voiv = n("""select string_agg(geography_source_code || ' ' || measure_codes || ' ' || period_label || '=' || value, '; '
            order by geography_source_code, measure_codes, period_label) from g where geography_source_code in ('mazowieckie', 'podkarpackie')
            and measure_codes in ('floor_area_per_person', 'persons_per_room', 'dwellings')""")
        note("notice", "nsp trial spot values", {"poland": spot, "voivodeships": voiv})
        rc = 0 if silver_ok and regress_ok and gold_ok and landing["second_run_unchanged"] and bronze["second_run_unchanged"] and not verify else 1
    except Exception:
        note("error", "nsp trial exception", traceback.format_exc()[-3500:])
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
        note("notice" if not left else "error", "nsp trial cleanup", {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left, "exit": rc})
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
