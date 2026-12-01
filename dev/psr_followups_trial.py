"""Dev trial of the #2922 follow-ups (ambiguity per printed row, TABL. 9 sex_code T) after step 2 (gus_psr2020 part 1 characteristics matrices) on the final code: Landing and Bronze of the
three declared workbooks into zz_dev_psr_matrix/ (both buckets) and namespace zz_dev_psr_matrix, each twice; the
branch's Silver SQL gus_psr2020_matrix (rendered with jinja, run in DuckDB) and its tests (unique, not_null,
accepted_values, completeness); every value cell of the matched sheets against Silver; the Silver rows written to a
scratch Iceberg table and put through warehouse/observations.py (the real per-block builder) with --trial, the Silver
table id pointed at the scratch table; the four scratch Gold tables read back: rows, grain by series_key x date_key,
rejected blocks, units, spot values for Poland. Everything written is removed at the end (finally). Never merged."""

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
SCRATCH = "zz_dev_psr_followups"
LAND = f"{SCRATCH}/01_landing"
SILVER_ID = (SCRATCH, "gus_psr2020_matrix")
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


def render(path: Path, tables: dict[str, str]) -> str:
    text = (ROOT / "warehouse/macros/xlsx_cells.sql").read_text() + (ROOT / "warehouse/macros/gus_matrix.sql").read_text()
    text += re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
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
    """The Silver rows as one Parquet file under the scratch prefix, registered in an unpartitioned scratch table."""
    from pyiceberg.schema import Schema
    from pyiceberg.types import NestedField

    kinds = {"VARCHAR": "VARCHAR", "INTEGER": "INTEGER", "DOUBLE": "DOUBLE", "BOOLEAN": "BOOLEAN", "BIGINT": "BIGINT"}
    columns = [(r[0], kinds[r[1]]) for r in con.sql("describe s").fetchall()]
    arrow = con.sql("select * from s").to_arrow_table()
    buf = io.BytesIO()
    pq.write_table(arrow, buf)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{SCRATCH}/silver/gus_psr2020_matrix/gus_psr2020_matrix-followups.parquet"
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
        bronze_stats = {
            "rows": cells.num_rows,
            "cz1_cells": n("select count(*) from trial_cells where entity = 'charakterystyka_cz1'"),
            "cz1_sha256": n("select max(raw_sha256) from trial_cells where entity = 'charakterystyka_cz1'"),
            "second_run_unchanged": snaps[0] == snaps[1],
        }
        ok_lb = landing["second_run_unchanged"] and not verify and not any(codes) and bronze_stats["second_run_unchanged"]
        note("notice" if ok_lb else "error", "psr matrix trial landing and bronze", {"landing": landing,
                                                                                  "bronze": bronze_stats})

        # Silver and its tests
        sql = render(ROOT / f"warehouse/models/silver/{SOURCE}/{SOURCE}_matrix.sql", {f"{SOURCE}_cells": "trial_cells"})
        con.sql("create table s as " + sql)
        con.sql("create table s2 as " + sql)
        spec = [m for m in yaml.safe_load((ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml").read_text())["models"]
                if m["name"] == f"{SOURCE}_matrix"][0]
        fails = {
            "unique cell": n("select count(*) from (select 1 from s group by entity, sheet_name, row_number, "
                             "column_number having count(*) > 1)"),
            "unique key": n("select count(*) from (select 1 from s where not ambiguous group by table_code, scope_code, "
                            "unit_code, item_path, group_code, period_year having count(*) > 1)"),
        }
        for column in spec["columns"]:
            for test in column["tests"]:
                if test == "not_null":
                    fails[f"not_null {column['name']}"] = n(f"select count(*) from s where {column['name']} is null")
                elif isinstance(test, dict) and "accepted_values" in test:
                    con.execute("create or replace temp table allowed as select unnest(?) as v",
                                [test["accepted_values"]["arguments"]["values"]])
                    fails[f"accepted_values {column['name']}"] = n(
                        f"select count(*) from s where {column['name']} not in (select v from allowed)")
        complete = render(ROOT / f"warehouse/tests/{SOURCE}_matrix_complete.sql", {f"{SOURCE}_matrix": "s"})
        complete_rows = con.sql(f"select * from ({complete}) limit 12").fetchall()
        fails["complete"] = len(complete_rows)
        # every number or GUS symbol in a value column of a matched sheet is a Silver row
        missed = con.sql("""
            with c as (
                select sheet_name, row_number, column_number from trial_cells
                where entity = 'charakterystyka_cz1' and column_number > 1
                    and (regexp_matches(trim(value_text), '^-?[0-9]+(\\.[0-9]+)?([eE][-+]?[0-9]+)?$')
                        or trim(value_text) in ('-', '.', '#', 'x'))
            ),
            spec_cols as (
                select sheet_name, min(column_number) as spec_col from trial_cells
                where entity = 'charakterystyka_cz1' and regexp_matches(trim(value_text), '^(?i)specifica') group by 1
            )
            select c.sheet_name, count(*) from c
            join (select distinct sheet_name from s) using (sheet_name)
            join spec_cols using (sheet_name)
            left join s using (sheet_name, row_number, column_number)
            where s.row_number is null and c.column_number < spec_cols.spec_col
            group by 1""").fetchall()
        silver = {
            "rows": n("select count(*) from s"),
            "rebuild_same": n("select count(*) from (select * from s except all select * from s2)") == 0,
            "tests": len(fails), "failures": {k: v for k, v in fails.items() if v} or "none",
            "complete_rows": [list(map(str, r)) for r in complete_rows],
            "value_cells_not_read": missed or "none",
            "items": n("select count(distinct item_path) from s"),
            "per_table": n("select string_agg(table_code || '/' || scope_code || ' ' || c, ', ' order by table_code, "
                           "scope_code) from (select table_code, scope_code, count(*) c from s group by all)"),
            "units": n("select string_agg(unit_code || '=' || c, ' ' order by unit_code) from (select unit_code, count(*) c "
                       "from s group by 1)"),
            "status": n("select string_agg(cell_status || '=' || c, ' ') from (select cell_status, count(*) c from s group by 1)"),
            "ambiguous": n("select count(*) from s where ambiguous"),
            # the rule before this change (per cell) on the same rows, to show what changes
            "ambiguous_old_rule": n("select count(*) from (select count(*) over (partition by table_code, scope_code, "
                                    "unit_code, item_path, group_code, period_year) > 1 a from s) where a"),
            "ambiguous_per_table": n("select string_agg(table_code || '/' || scope_code || ' ' || c, ', ' order by 1) "
                                     "from (select table_code, scope_code, count(*) c from s where ambiguous group by all)"),
            "newly_ambiguous_paths": [r[0][-150:] for r in con.sql("""
                select distinct table_code || '/' || scope_code || ' ' || item_path from (
                    select *, count(*) over (partition by table_code, scope_code, unit_code, item_path, group_code,
                        period_year) > 1 as old_a from s) where ambiguous and not old_a limit 12""").fetchall()],
            "ambiguous_paths_with_one_row": n("select count(*) from (select 1 from s where ambiguous group by table_code, "
                                              "scope_code, unit_code, item_path, period_year having count(distinct "
                                              "sheet_name || row_number) < 2)"),
            "no_value": n("select count(*) from s where value is null"),
        }
        silver_ok = not any(fails.values()) and silver["rebuild_same"] and not missed
        note("notice" if silver_ok else "error", "psr matrix trial silver", silver)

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
        con.sql("create view g_series_sex as select series_key, measure_key, sex_key as sex_code from g_series")
        unit_codes = {r["unit_code"] for r in seed("unit_map") if r["source_system"] == SOURCE}
        units = {r["unit_key"] for r in seed("unit")}
        decimals = {r["unit_key"] for r in seed("unit_decimals")}
        gold = {
            "builder": {k: v for k, v in summary.items() if not isinstance(v, (list, dict)) or len(str(v)) < 400},
            "silver_rows_written": silver_rows,
            "rows": gold_tables["observations"].num_rows,
            "expected_rows": n("select count(*) from s where value is not null and not ambiguous"),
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
            "total_series": n("select count(*) from g_series where is_total"),
            "sex_code_by_table": n("""select string_agg(t || ' ' || sx || '=' || c, ', ' order by 1)
                from (select split_part(measure_key, ':', 4) t, sex_code sx, count(*) c from g_series_sex group by all)"""),
            "tabl_09_series_without_sex": n("select count(*) from g_series_sex where measure_key like '%:tabl_09:%' "
                                            "and sex_code = '_Z'"),
            "other_tables_with_sex": n("select count(*) from g_series_sex where measure_key not like '%:tabl_09:%' "
                                       "and sex_code <> '_Z'"),
            "tabl_08_total_series": n("select count(*) from g_series where measure_key like '%:tabl_08:%' and is_total"),
            "max_key_length": n("select max(length(measure_key)) from g_measures"),
            "unmapped_units": sorted({r[0] for r in con.sql("select distinct unit_key from g_measures").fetchall()}
                                     - unit_codes - {"ha", "heads"}),
            "units_without_row_or_decimals": sorted({r["unit_key"] for r in seed("unit_map")
                                                     if r["source_system"] == SOURCE} - (units & decimals)),
            "rejected": [{k: str(v)[:120] for k, v in r.items()} for r in rejected][:5],
        }
        gold_ok = summary.get("result") == "complete" and not gold["tabl_09_series_without_sex"] \
            and not gold["other_tables_with_sex"] and not gold["tabl_08_total_series"] \
            and gold["rows"] == gold["expected_rows"] and not gold["dup_series_date"] \
            and gold["freq_per_measure_max"] == 1 and not gold["null_names"] and not gold["unmapped_units"] \
            and not gold["units_without_row_or_decimals"] and not rejected
        note("notice" if gold_ok else "error", "psr matrix trial gold", gold)
        spot = con.sql("""
            select regexp_replace(o.measure_key, '^gus_psr2020:gus_psr2020_matrix:', '') || ' '
                || regexp_replace(s.breakdown_json, '[{}"]', '', 'g') || ' = ' || o.value
            from g_observations as o join g_series as s using (series_key)
            where (o.measure_key like '%:tabl_03:Gospodarstwa ogółem@A')
                or (o.measure_key like '%:tabl_09:Gospodarstwa ogółem@A' and s.breakdown_json in
                    ('{"sex":"M"}', '{"sex":"F"}', '{}'))
                or (o.measure_key like '%:ha:tabl_03:Powierzchnia > użytków rolnych@A' and s.is_total)
                or (o.measure_key like '%:heads:tabl_03:Pogłowie > świń@A' and s.is_total)
                or (o.measure_key like '%:pieces:tabl_03:Liczba ciągników o mocy silnika > ogółem@A' and s.is_total)
                or (o.measure_key like '%:kg_per_ha:tabl_03:%' and s.is_total)
                or (o.measure_key like '%:lsu:tabl_04:%' and s.is_total)
                or (o.measure_key like '%:thousand_eur:tabl_12:%' and s.is_total)
                or (o.measure_key like '%:tabl_07:Gospodarstwa ogółem@A')
                or (o.measure_key like '%:tabl_12:Gospodarstwa ogółem@A' and s.breakdown_json like '%field_crops%')
            order by 1""").fetchall()
        consistency = {
            "tabl_09_M_plus_F_vs_total": n("""select string_agg(x, ' ') from (select sum(o.value) filter (where
                s.breakdown_json in ('{"sex":"M"}', '{"sex":"F"}')) || '/' || sum(o.value) filter (where s.is_total) x
                from g_observations o join g_series s using (series_key)
                where o.measure_key like '%:tabl_09:Gospodarstwa ogółem@A')"""),
            "tabl_04_area_groups_vs_total": n("""select string_agg(x, ' ') from (select sum(o.value) filter (where
                not s.is_total) || '/' || sum(o.value) filter (where s.is_total) x
                from g_observations o join g_series s using (series_key)
                where o.measure_key like '%:tabl_04:Gospodarstwa ogółem@A' and s.breakdown_json not like '%holding%')"""),
        }
        note("notice", "psr matrix trial spot values (Poland)", {"values": [r[0][-160:] for r in spot][:40],
                                                                 "consistency": consistency})
        rc = 0 if ok_lb and silver_ok and gold_ok else 1
    except Exception:
        note("error", "psr matrix trial exception", traceback.format_exc()[-3500:])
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
        note("notice" if not left else "error", "psr matrix trial cleanup",
             {"objects_removed": removed, "tables_dropped": dropped, "objects_left": left, "exit": rc})
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
