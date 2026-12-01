"""Dev trial of #2922 step 4 (gus_psr2020: part 1 TABL. 2 and 10 and the annex national tables; annex Tabl. 31) on the
final code: Landing and Bronze of the three declared workbooks into zz_dev_psr_national/ (both buckets) and namespace
zz_dev_psr_national, each twice; the branch's Silver SQL of gus_psr2020_tables and gus_psr2020_matrix (rendered with
jinja, run in DuckDB) and their tests (unique, not_null, accepted_values, completeness); main's Silver, curated build
and Gold-by-rule SQL on the same Bronze (rows of the tables main already reads must be identical); every value row of
the read blocks named by the row lists (gus_grid diagnose); the curated build stage with the TERYT names
(silver.teryt_terc, read-only); the matrix Silver written to a scratch Iceberg table and put through
warehouse/observations.py (the real per-block builder) with --trial; the scratch Gold tables read back: rows, grain by
series_key x date_key, units, names, spot values for Poland. Everything written is removed at the end (finally).
Production is only read. Never merged."""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import re
import sys
import traceback

import duckdb
import jinja2
import pyarrow.parquet as pq
import yaml

from ingestion.common import bronze_files as bf
from ingestion.common import bulk_bronze, report
from ingestion.common.r2 import catalog, req, s3
from ingestion.to_bronze import gus_psr2020 as bronze
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "gus_psr2020"
SCRATCH = "zz_dev_psr_national"
LAND = f"{SCRATCH}/01_landing"
SILVER_ID = (SCRATCH, "gus_psr2020_matrix")
NEW_TABLES = ("tabl_02", "tabl_10", "aneks_01", "aneks_02", "aneks_09", "aneks_10", "aneks_14", "aneks_15", "aneks_19",
              "aneks_20", "aneks_25", "aneks_28", "aneks_29", "aneks_33")
COUNT = {"n": 0}


def note(level: str, title: str, data) -> None:
    COUNT["n"] += 1
    msg = json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":"))[:3900]
    if COUNT["n"] > 10 or not os.environ.get("GITHUB_ACTIONS"):
        print(f"{level} | {title} | {msg}", flush=True)
        return
    msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title={title}::{msg}", flush=True)


def quiet(level, title, payload=None, *args, **kwargs):
    print(f"ANNOTATION {level} | {title} | {json.dumps(payload, default=str, ensure_ascii=False)[:3000]}", flush=True)


def render(path: Path, tables: dict[str, str], extra: str = "") -> str:
    text = "".join((ROOT / f"warehouse/macros/{m}.sql").read_text() for m in ("xlsx_cells", "gus_tables", "gus_matrix",
                                                                              "gus_grid"))
    text += re.sub(r"\{\{ config\(.*?\) \}\}", "", Path(path).read_text(), flags=re.S) + extra
    env = jinja2.Environment(extensions=["jinja2.ext.do"])
    return env.from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


def seed(name: str) -> list[dict]:
    out = []
    for path in sorted((ROOT / f"warehouse/seed_rows/{name}").glob("*.csv")):
        out += list(csv.DictReader(open(path, encoding="utf-8")))
    return out


def landed(client, bucket) -> list[tuple[str, int]]:
    out = []
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{LAND}/"):
        out += [(o["Key"], o["Size"]) for o in page.get("Contents", [])]
    return sorted(out)


def write_silver(cat, client, con) -> int:
    """The matrix Silver rows as one Parquet file under the scratch prefix, registered in an unpartitioned table."""
    from pyiceberg.schema import Schema
    from pyiceberg.types import NestedField

    kinds = {"VARCHAR": "VARCHAR", "INTEGER": "INTEGER", "DOUBLE": "DOUBLE", "BOOLEAN": "BOOLEAN", "BIGINT": "BIGINT"}
    columns = [(r[0], kinds[r[1]]) for r in con.sql("describe s").fetchall()]
    arrow = con.sql("select * from s").to_arrow_table()
    buf = io.BytesIO()
    pq.write_table(arrow, buf)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{SCRATCH}/silver/gus_psr2020_matrix/gus_psr2020_matrix-trial.parquet"
    client.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    try:
        cat.create_namespace(SCRATCH)
    except Exception:  # created by the Bronze load
        pass
    schema = Schema(*[NestedField(i, n, bf.TYPES[k], required=False) for i, (n, k) in enumerate(columns, start=1)])
    table = cat.create_table(SILVER_ID, schema=schema)
    with table.transaction() as tx:
        tx.set_properties(**{"schema.name-mapping.default": table.schema().name_mapping.model_dump_json()})
    table = cat.load_table(SILVER_ID)
    table.add_files([f"s3://{bucket}/{key}"])
    return arrow.num_rows


def silver_tests(con, n, model: str, table: str, key: str, where: str = "") -> dict:
    spec = [m for m in yaml.safe_load((ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml").read_text())["models"]
            if m["name"] == model][0]
    fails = {"unique key": n(f"select count(*) from (select 1 from {table} {where} group by {key} having count(*) > 1)")}
    for column in spec["columns"]:
        for test in column["tests"]:
            if test == "not_null":
                fails[f"not_null {column['name']}"] = n(f"select count(*) from {table} where {column['name']} is null")
            elif isinstance(test, dict) and "accepted_values" in test:
                con.execute("create or replace temp table allowed as select unnest(?) as v",
                            [test["accepted_values"]["arguments"]["values"]])
                fails[f"accepted_values {column['name']}"] = n(
                    f"select count(*) from {table} where {column['name']} not in (select v from allowed)")
    complete = render(ROOT / f"warehouse/tests/{model}_complete.sql", {model: table})
    rows = con.sql(f"select * from ({complete}) limit 12").fetchall()
    fails["complete"] = len(rows)
    return {"failures": {k: v for k, v in fails.items() if v} or "none", "tests": len(fails),
            "complete_rows": [list(map(str, r)) for r in rows]}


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
                   "second_run_unchanged": states[0] == states[1]}
        snaps = []
        for attempt in (1, 2):
            print(f"\n##### bronze load {attempt}", flush=True)
            bronze.bronze_load(entities, landing_root=LAND, namespace=SCRATCH)
            snap = cat.load_table((SCRATCH, f"{SOURCE}_cells")).current_snapshot()
            snaps.append(snap.snapshot_id if snap else None)
        cells = cat.load_table((SCRATCH, f"{SOURCE}_cells")).scan().to_arrow()
        con.register("trial_cells", cells)
        try:
            rejected_files = cat.load_table((SCRATCH, f"{SOURCE}_rejected_files")).scan().to_arrow().num_rows
        except Exception:
            rejected_files = 0
        bronze_stats = {
            "rows": cells.num_rows,
            "per_entity": n("select string_agg(entity || '=' || c || ' ' || left(s, 12), ', ' order by entity) from "
                            "(select entity, count(*) c, max(raw_sha256) s from trial_cells group by 1)"),
            "rejected_files": rejected_files,
            "second_run_unchanged": snaps[0] == snaps[1],
        }
        ok_lb = landing["second_run_unchanged"] and not verify and not any(codes) \
            and bronze_stats["second_run_unchanged"] and not rejected_files
        note("notice" if ok_lb else "error", "psr national trial landing and bronze", {"landing": landing,
                                                                                    "bronze": bronze_stats})

        # Silver: branch and main on the same Bronze
        cells_map = {f"{SOURCE}_cells": "trial_cells"}
        matrix = ROOT / f"warehouse/models/silver/{SOURCE}/{SOURCE}_matrix.sql"
        tables = ROOT / f"warehouse/models/silver/{SOURCE}/{SOURCE}_tables.sql"
        con.sql("create table s as " + render(matrix, cells_map))
        con.sql("create table s2 as " + render(matrix, cells_map))
        con.sql("create table t as " + render(tables, cells_map))
        con.sql("create table s_main as " + render(ROOT / "dev/main_gus_psr2020_matrix.sql", cells_map))
        con.sql("create table t_main as " + render(ROOT / "dev/main_gus_psr2020_tables.sql", cells_map))
        diag_src = re.sub(r"select \* from \(\{\{ gus_matrix_values.*", "select * from ({{ gus_grid_values(source("
                          "'gus_psr2020', 'gus_psr2020_cells'), grid, diagnose=true) }})", matrix.read_text(), flags=re.S)
        (ROOT / "dev/_diag.sql").write_text(diag_src)
        unnamed = con.sql(render(ROOT / "dev/_diag.sql", cells_map)).fetchall()
        mcols = ("table_code, scope_code, unit_code, item_path, item_path_en, group_code, period_year, entity, sheet_name, "
                 "row_number, column_number, header_path, value_text, value, cell_status, ambiguous")
        tcols = ("table_code, measure_code, unit_code, area_name, group_code, period_year, entity, sheet_name, row_number, "
                 "column_number, value_text, value, cell_status")
        new = "(" + ", ".join(f"'{t}'" for t in NEW_TABLES) + ")"
        matrix_tests = silver_tests(con, n, f"{SOURCE}_matrix", "s", "table_code, scope_code, unit_code, item_path, "
                                    "group_code, period_year", "where not ambiguous")
        cell_dups = n("select count(*) from (select 1 from s group by entity, sheet_name, row_number, column_number "
                      "having count(*) > 1)")
        tables_tests = silver_tests(con, n, f"{SOURCE}_tables", "t", "table_code, measure_code, area_name, group_code, "
                                    "period_year")
        silver = {
            "matrix_rows": n("select count(*) from s"),
            "matrix_new_rows": n(f"select count(*) from s where table_code in {new}"),
            "matrix_rebuild_same": n("select count(*) from (select * from s except all select * from s2)") == 0,
            "matrix_tests": matrix_tests, "matrix_cell_dups": cell_dups,
            "matrix_main_rows": n("select count(*) from s_main"),
            "matrix_main_vs_branch_old": n(
                f"select (select count(*) from (select {mcols} from s_main except all select {mcols} from s where "
                f"table_code not in {new})) + (select count(*) from (select {mcols} from s where table_code not in {new} "
                f"except all select {mcols} from s_main))"),
            "tables_rows": n("select count(*) from t"), "tables_tests": tables_tests,
            "tables_main_rows": n("select count(*) from t_main"),
            "tables_main_vs_branch_old": n(
                f"select (select count(*) from (select {tcols} from t_main except all select {tcols} from t where "
                f"table_code <> 'report_machines_count')) + (select count(*) from (select {tcols} from t where table_code "
                f"<> 'report_machines_count' except all select {tcols} from t_main))"),
            "unnamed_value_rows": [f"{r[0]} r{r[2]} b{r[3]} {r[4][:40]}" for r in unnamed],
            "new_per_table": n(f"select string_agg(table_code || '/' || scope_code || ' ' || c, ', ' order by table_code, "
                               f"scope_code) from (select table_code, scope_code, count(*) c from s where table_code in "
                               f"{new} group by all)"),
            "new_status": n(f"select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from s "
                            f"where table_code in {new} group by 1)"),
            "new_no_value": n(f"select string_agg(table_code || ' r' || row_number || ' c' || column_number || ' ' || "
                              f"value_text, '; ') from s where table_code in {new} and value is null"),
        }
        unexpected_unnamed = [r for r in unnamed if not re.match(r"^(W % ogółem)$", r[4])]
        silver_ok = matrix_tests["failures"] == "none" and tables_tests["failures"] == "none" and not cell_dups \
            and silver["matrix_rebuild_same"] and not silver["matrix_main_vs_branch_old"] \
            and not silver["tables_main_vs_branch_old"] and not unexpected_unnamed
        note("notice" if silver_ok else "error", "psr national trial silver", silver)

        # curated build stage (KPI layer): branch vs main, TERYT names read-only from production
        terc = cat.load_table(("silver", "teryt_terc")).scan(selected_fields=("terc_code", "name_pl", "unit_level")).to_arrow()
        con.register("terc", terc)
        con.sql(f"""create table geo as select '{SOURCE}' as source_system, lower(name_pl) as source_code,
            'TERC:' || terc_code as geography_key from terc where unit_level = 'wojewodztwo'
            union all select '{SOURCE}', 'polska', 'PL'""")
        con.sql("create table g as " + render(ROOT / f"warehouse/models/gold/poc_build_{SOURCE}.sql",
                                              {f"{SOURCE}_tables": "t", "poc_map_geography": "geo"}))
        con.sql("create table g_main as " + render(ROOT / "dev/main_poc_build_gus_psr2020.sql",
                                                   {f"{SOURCE}_tables": "t_main", "poc_map_geography": "geo"}))
        gcols = ("source_system, block_id, block_name, measure_key, measure_name, measure_codes, unit_code, unit_name, "
                 "geography_source_code, geography_key, frequency, date_key, period_label, breakdown_json, sex_code, "
                 "is_total, value, observation_status_key")
        names = {r["measure_key"] for r in seed("measure_name")}
        unit_codes = {r["unit_code"] for r in seed("unit_map") if r["source_system"] == SOURCE}
        units = {r["unit_key"] for r in seed("unit")}
        decimals = {r["unit_key"] for r in seed("unit_decimals")}
        curated = {
            "rows": n("select count(*) from g"), "main_rows": n("select count(*) from g_main"),
            "main_vs_branch_old": n(
                f"select (select count(*) from (select {gcols} from g_main except all select {gcols} from g where "
                f"measure_codes <> 'machines')) + (select count(*) from (select {gcols} from g where measure_codes <> "
                f"'machines' except all select {gcols} from g_main))"),
            "dup_series_date": n("select count(*) from (select 1 from g group by measure_key, geography_key, "
                                 "breakdown_json, date_key having count(*) > 1)"),
            "unmatched_geo": n("select count(*) from g where geography_key = '_X'"),
            "null_names": n("select count(*) from g where measure_name is null or unit_name is null or block_id is null"),
            "new_measures_without_name_row": sorted(
                {r[0] for r in con.sql("select distinct measure_key from g except select measure_key from g_main").fetchall()}
                - names),
            "old_measures_without_name_row_on_main": len({r[0] for r in con.sql("select distinct measure_key from g_main")
                                                          .fetchall()} - names),
            "unmapped_units": sorted({r[0] for r in con.sql("select distinct unit_code from g").fetchall()} - unit_codes),
            "machines_PL": n("select string_agg(regexp_replace(breakdown_json, '[{}\"]', '', 'g') || ' ' || period_label "
                             "|| '=' || value, ', ' order by breakdown_json, period_label) from g where measure_codes = "
                             "'machines' and geography_key = 'PL'"),
        }
        curated_ok = not curated["main_vs_branch_old"] and not curated["dup_series_date"] \
            and not curated["unmatched_geo"] and not curated["null_names"] \
            and not curated["new_measures_without_name_row"] and not curated["unmapped_units"] \
            and curated["rows"] == curated["main_rows"] + 238
        note("notice" if curated_ok else "error", "psr national trial curated build", curated)

        # Gold by rule: main's and the branch's SQL on the branch Silver (the old tables must give the same rows)
        con.sql("create view silver as select * from s")
        con.sql("create table gr as " + (ROOT / "warehouse/entity/gold_gus_psr2020_build.sql").read_text())
        con.sql("create view silver_main as select * from s_main")
        con.sql("create table gr_main as " + (ROOT / "dev/main_gold_gus_psr2020_build.sql").read_text().replace(
            "from silver as s", "from silver_main as s"))
        rcols = ("measure_key, measure_codes, unit_code, geography_key, frequency, date_key, breakdown_json, "
                 "breakdown_label_json, sex_code, is_total, value, observation_status_key")
        rule_compare = {
            "rows": n("select count(*) from gr"), "main_rows": n("select count(*) from gr_main"),
            "main_vs_branch_old": n(
                f"select (select count(*) from (select {rcols} from gr_main except all select {rcols} from gr where "
                f"measure_codes not in {new})) + (select count(*) from (select {rcols} from gr where measure_codes not in "
                f"{new} except all select {rcols} from gr_main))"),
            "names_changed_old": n(f"select count(*) from (select distinct a.measure_key from gr a join gr_main b using "
                                   f"(measure_key) where a.measure_name <> b.measure_name)"),
        }

        # Gold by rule through the real builder, Silver read from the scratch table
        silver_rows = write_silver(cat, client, con)
        from warehouse import observations

        observations.annotate = quiet
        observations.SOURCES[SOURCE]["tables"] = {"gus_psr2020_matrix": (SILVER_ID, "gold_gus_psr2020_build")}
        summary = observations.run(["--source", SOURCE, "--trial", SCRATCH, "--only", "gus_psr2020_matrix",
                                    "--minutes", "30", "--workers", "1"])
        gold_tables = {}
        for name in ("observations", "series", "measures", "geography"):
            gold_tables[name] = cat.load_table((SCRATCH, f"{SOURCE}_{name}")).scan().to_arrow()
            con.register(f"g_{name}", gold_tables[name])
        try:
            rejected = cat.load_table((SCRATCH, "observations_rejected")).scan().to_arrow().to_pylist()
        except Exception:
            rejected = []
        gold = {
            "compare_main": rule_compare,
            "builder": {k: v for k, v in summary.items() if not isinstance(v, (list, dict)) or len(str(v)) < 300},
            "silver_rows_written": silver_rows,
            "rows": gold_tables["observations"].num_rows,
            "expected_rows": n("select count(*) from s where value is not null and not ambiguous"),
            "new_rows": n(f"select count(*) from g_observations o join g_measures m on m.measure_key = o.measure_key where "
                          f"m.measure_codes in {new}"),
            "series": gold_tables["series"].num_rows,
            "measures": gold_tables["measures"].num_rows,
            "dup_series_date": n("select count(*) from (select 1 from g_observations group by series_key, date_key "
                                 "having count(*) > 1)"),
            "freq_per_measure_max": n("select max(c) from (select count(distinct frequency) c from g_observations "
                                      "group by measure_key)"),
            "geographies": n("select string_agg(distinct geography_key, ',') from g_observations"),
            "dates": n("select string_agg(distinct cast(date_key as varchar), ',') from g_observations"),
            "status": n("select string_agg(observation_status_key || '=' || c, ' ') from (select observation_status_key, "
                        "count(*) c from g_observations group by 1)"),
            "null_names": n("select count(*) from g_measures where measure_name is null or unit_name is null"),
            "max_key_length": n("select max(length(measure_key)) from g_measures"),
            "unmapped_units": sorted({r[0] for r in con.sql("select distinct unit_key from g_measures").fetchall()}
                                     - unit_codes - {"ha", "heads", "ha_per_holding"}),
            "units_without_row_or_decimals": sorted({r["unit_key"] for r in seed("unit_map")
                                                     if r["source_system"] == SOURCE} - (units & decimals)),
            "rejected": [{k: str(v)[:120] for k, v in r.items()} for r in rejected][:5],
        }
        gold_ok = summary.get("result") == "complete" and not rule_compare["main_vs_branch_old"] \
            and gold["rows"] == gold["expected_rows"] and not gold["dup_series_date"] \
            and gold["freq_per_measure_max"] == 1 and not gold["null_names"] and not gold["unmapped_units"] \
            and not gold["units_without_row_or_decimals"] and not rejected
        note("notice" if gold_ok else "error", "psr national trial gold", gold)
        spot = con.sql(f"""
            select m.measure_codes || ' ' || regexp_replace(o.measure_key, '^gus_psr2020:gus_psr2020_matrix:[^:]+:[^:]+:',
                '') || ' ' || regexp_replace(s.breakdown_json, '[{{}}"]', '', 'g') || ' ' || year(o.date_key) || ' = '
                || o.value
            from g_observations as o join g_series as s using (series_key) join g_measures as m on m.measure_key = o.measure_key
            where m.measure_codes in {new} and (s.is_total or s.breakdown_json in ('{{"holding_group":"private_farms"}}',
                '{{"area_group":"le_1"}}', '{{"animal":"cattle"}}', '{{"machine":"tractors"}}',
                '{{"income_source":"pensions"}}', '{{"labour":"family","holding_group":"private_farms"}}',
                '{{"holding_group":"legal_persons"}}'))
                and (m.measure_codes not in ('aneks_09', 'aneks_14', 'aneks_19', 'aneks_25', 'aneks_28', 'tabl_02')
                    or regexp_matches(o.measure_key, '(Powierzchnia gruntów ogółem|Zboża ogółem|Bydło|Nawozy mineralne|Ciągniki ogółem|Ogółem|W tysiącach AWU|W kg)@A$'))
            order by 1""").fetchall()
        consistency = {
            "aneks_01_groups_vs_total": n("""select string_agg(x, ' ') from (select year(o.date_key) || ':' ||
                sum(o.value) filter (where s.breakdown_json like '%area_group%' and s.breakdown_json not like '%_1"%'
                and s.breakdown_json not like '%holding%') || '/' || sum(o.value) filter (where s.is_total) x
                from g_observations o join g_series s using (series_key) join g_measures m on m.measure_key = o.measure_key
                where m.measure_codes = 'aneks_01' group by year(o.date_key))"""),
            "tabl_10_types_vs_private_total": n("""select sum(o.value) filter (where s.breakdown_json like '%labour%')
                || '/' || sum(o.value) filter (where s.breakdown_json = '{"holding_group":"private_farms"}')
                from g_observations o join g_series s using (series_key) join g_measures m on m.measure_key = o.measure_key
                where m.measure_codes = 'tabl_10' and s.breakdown_json not like '%area_group%'
                and s.breakdown_json not like '%legal%'"""),
            "tabl_02_vs_tabl_03_holdings_2020": n("""select string_agg(m.measure_codes || '=' || o.value, ' ')
                from g_observations o join g_series s using (series_key) join g_measures m on m.measure_key = o.measure_key
                where s.is_total and year(o.date_key) = 2020 and (o.measure_key like '%:tabl_02:Liczba gospodarstw > Ogółem@A'
                or o.measure_key like '%:tabl_03:Gospodarstwa ogółem@A')"""),
        }
        note("notice", "psr national trial spot values (Poland)", {"values": [r[0][-150:] for r in spot][:45],
                                                                   "consistency": consistency})
        rc = 0 if ok_lb and silver_ok and curated_ok and gold_ok else 1
    except Exception:
        note("error", "psr national trial exception", traceback.format_exc()[-3500:])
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
        note("notice" if not left else "error", "psr national trial cleanup",
             {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left, "exit": rc})
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
