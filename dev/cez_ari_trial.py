"""Dev trial of cez_ari (#3479) on the rework head (per-block Gold): Landing and Bronze into zz_dev_cez_ari/ (both buckets) and
namespace zz_dev_cez_ari, each twice (the second Landing run must download nothing, the second Bronze load append
nothing); Bronze profiled; the branch's Silver SQL and its tests (yml tests, the completeness test, the
Bronze-to-Silver test); Silver and the geography map (from production gold.dim_geography, read only) written to scratch
Iceberg tables and put through warehouse/observations.py (the real per-block builder) with --trial; the grain check by series_key x date_key and spot values for Poland; the source/licence/unit rows.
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
from ingestion.to_bronze.cez_ari import load as bronze
from ingestion.to_landing import cez_ari as landing
from ingestion.to_landing.patterns import bulk_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "cez_ari"
SCRATCH = "zz_dev_cez_ari"
LAND = f"{SCRATCH}/01_landing"
SW = "cez_ari_weekly"
ROWS = "cez_ari_rows"


def quiet(fn, *args, **kwargs):
    os.environ["GITHUB_ACTIONS"] = "false"
    try:
        return fn(*args, **kwargs)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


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
    return con.sql(f"select * from ({render(path, tables)}) limit 8").fetchall()


def write_table(cat, client, con, relation: str, ident: tuple[str, str]) -> int:
    """A DuckDB relation as one Parquet file under the scratch prefix, registered in an unpartitioned scratch table."""
    import io

    import pyarrow.parquet as pq
    from pyiceberg.schema import Schema
    from pyiceberg.types import NestedField

    arrow = con.sql(f"select * from {relation}").to_arrow_table()
    alias = {"TIMESTAMP WITH TIME ZONE": "TIMESTAMPTZ"}
    columns = [(r[0], alias.get(r[1], r[1])) for r in con.sql(f"describe {relation}").fetchall()]
    buf = io.BytesIO()
    pq.write_table(arrow, buf)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{SCRATCH}/silver/{ident[1]}/{ident[1]}-trial.parquet"
    client.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    try:
        cat.create_namespace(SCRATCH)
    except Exception:  # noqa: BLE001  created by the Bronze load
        pass
    schema = Schema(*[NestedField(i, c, bf.TYPES[k], required=False) for i, (c, k) in enumerate(columns, start=1)])
    table = cat.create_table(ident, schema=schema)
    with table.transaction() as tx:
        tx.set_properties(**{"schema.name-mapping.default": table.schema().name_mapping.model_dump_json()})
    cat.load_table(ident).add_files([f"s3://{bucket}/{key}"])
    return arrow.num_rows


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
            codes.append(quiet(landing.extract, 30, landing_root=LAND))
            seconds.append(round(time.monotonic() - t0))
            states.append(landed_state(client, land_bucket))
        held = landing.held(LAND)
        verify_rc = quiet(bulk_file.main, SOURCE, "verify", landing_root=LAND, specs=[{"entity": e} for e in held])
        specs, summary = landing.discover()
        files = [k for k, _ in states[0] if not k.endswith(".receipt.json")]
        receipts = [r for e in held for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, e, LAND))]
        raw = b""
        if files:
            raw = client.get_object(Bucket=land_bucket, Key=files[0])["Body"].read()
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "not utf-8 (cp1250 path)"
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "objects_after_runs": [len(s) for s in states],
            "held": sorted(held),
            "newest": summary["newest"],
            "csv_resources": summary["csv_resources"],
            "other_resources": summary["other_resources"][:6],
            "versions": sorted({(r["entity"], r["version_token"], r["source_url"][-60:]) for r in receipts}),
            "encoding": encoding,
            "header": raw.split(b"\n", 1)[0][:120].decode("ascii", "replace"),
            "data_lines": raw.count(b"\n") - 1 if raw else 0,
        }
        ok = not any(codes) and len(held) == 1 and states[0] == states[1] and len(files) == 1
        annotate("notice" if ok else "error", "cez_ari trial landing", landing_stats)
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
        numeric = "'^[0-9]+$'"
        bronze_stats = {
            "rows": rows.num_rows,
            "files": n("select count(distinct raw_sha256) from b"),
            "weeks": n("select count(distinct rok_tydzien) || ' ' || min(rok_tydzien) || '..' || max(rok_tydzien) "
                       "from b"),
            "seasons": n("select string_agg(sezon || '=' || c, ' ' order by sezon) from (select sezon, count(*) c "
                         "from b group by 1)"),
            "season_week_range": n("select min(cast(tydzien_sezonu as int)) || '..' || "
                                   "max(cast(tydzien_sezonu as int)) from b"),
            "age_groups": n("select string_agg(grupa_wiekowa || '=' || c, ' ' order by grupa_wiekowa) from (select "
                            "grupa_wiekowa, count(*) c from b group by 1)"),
            "teryt_distinct": n("select count(distinct teryt_pow) from b"),
            "teryt_len": n("select string_agg(l || '=' || c, ' ') from (select length(trim(teryt_pow)) l, "
                           "count(distinct teryt_pow) c from b group by 1)"),
            "rows_per_week": n("select min(c) || '..' || max(c) from (select rok_tydzien, count(*) c from b group "
                               "by 1)"),
            "empty_or_null": n("select count(*) from b where coalesce(trim(sezon), '') = '' or coalesce(trim("
                               "tydzien_sezonu), '') = '' or coalesce(trim(rok_tydzien), '') = '' or coalesce(trim("
                               "grupa_wiekowa), '') = '' or coalesce(trim(teryt_pow), '') = '' or coalesce(trim("
                               "lb_zdarzen_med_ari), '') = '' or coalesce(trim(lb_zdarzen_med), '') = ''"),
            "non_numeric_ari": n(f"select count(*) || ' ' || coalesce(string_agg(distinct trim(lb_zdarzen_med_ari), "
                                 f"'|'), '') from b where not regexp_matches(trim(lb_zdarzen_med_ari), {numeric})"),
            "non_numeric_all": n(f"select count(*) || ' ' || coalesce(string_agg(distinct trim(lb_zdarzen_med), '|'),"
                                 f" '') from b where not regexp_matches(trim(lb_zdarzen_med), {numeric})"),
            "zeros_ari_all": n("select count(*) filter (where trim(lb_zdarzen_med_ari) = '0') || '/' || count(*) "
                               "filter (where trim(lb_zdarzen_med) = '0') from b"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "cez_ari trial bronze",
                 bronze_stats)

        con.sql(f"create table {SW} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{SW}.sql", {ROWS: "b"}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        complete = run_test(con, ROOT / f"warehouse/tests/{SW}_complete.sql", {SW: SW})
        failures[f"{SW} complete"] = len(complete)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", {ROWS: "b", SW: SW})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": n(f"select count(*) from {SW}"),
            "weeks": n(f"select count(distinct week_start) || ' ' || min(week_start) || '..' || max(week_start) "
                       f"from {SW}"),
            "labels": n(f"select min(period_label) || '..' || max(period_label) from {SW}"),
            "powiats": n(f"select count(distinct area_code) from {SW}"),
            "padded_codes": n(f"select count(distinct area_code) || ' codes, ' || count(*) || ' rows' from {SW} "
                              f"where area_code <> area_code_published"),
            "age_groups": n(f"select count(distinct age_group) from {SW}"),
            "age_mapped": n(f"select coalesce(string_agg(age_group_published || '->' || age_group || '=' || c, ' '), "
                            f"'none') from (select age_group_published, age_group, count(*) c from {SW} where "
                            f"age_group <> age_group_published group by all)"),
            "status": n(f"select string_agg(ari_events_status || '/' || all_events_status || '=' || c, ' ') from ("
                        f"select ari_events_status, all_events_status, count(*) c from {SW} group by all)"),
            "zeros_ari_all": n(f"select count(*) filter (where ari_events = 0) || '/' || count(*) filter (where "
                               f"all_events = 0) from {SW}"),
            "ari_gt_all": n(f"select count(*) from {SW} where ari_events > all_events"),
            "max_ari_cell": n(f"select ari_events || ' ' || area_code || ' ' || period_label || ' ' || age_group from "
                              f"{SW} order by ari_events desc limit 1"),
            "max_all_cell": n(f"select max(all_events) from {SW}"),
            "season_week_max": n(f"select max(season_week) from {SW}"),
            "absent_cells": n(f"with a as (select w.period_label, g.age_group, p.area_code from (select distinct "
                              f"period_label from {SW}) w cross join (select distinct age_group from {SW}) g cross "
                              f"join (select distinct area_code from {SW}) p), m as (select a.* from a anti join {SW} s"
                              f" on s.period_label = a.period_label and s.age_group = a.age_group and s.area_code = "
                              f"a.area_code) select count(*) || ': ' || coalesce(string_agg(period_label || ' ' || "
                              f"age_group || ' x' || c, ', ' order by period_label, age_group), '') from (select "
                              f"period_label, age_group, count(*) c from m group by all)"),
            "absent_cells_total": n(f"select count(distinct period_label) * 6840 - count(*) from {SW}"),
            "complete_fail": [list(map(str, r)) for r in complete[:6]],
            "missing_entities": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "cez_ari trial silver", silver_stats)

        # Gold by rule through the real per-block builder: Silver and the geography map as scratch Iceberg tables
        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo", geo)
        macro = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()
        body = macro.split(f"{{% macro poc_geography__{SOURCE}() %}}")[1].split("{% endmacro %}")[0]
        con.sql(f"create table map_geography as with {body} select source_system, source_code, geography_key "
                f"from {SOURCE}")
        silver_rows = write_table(cat, client, con, SW, (SCRATCH, SW))
        write_table(cat, client, con, "map_geography", (SCRATCH, "map_geography"))
        from warehouse import observations

        observations.annotate = lambda level, title, payload=None, *a, **k: print("BUILDER", level, title, flush=True)
        observations.SOURCES[SOURCE]["tables"] = {SW: ((SCRATCH, SW), "gold_cez_ari_build")}
        observations.SOURCES[SOURCE]["lookups"]["geo_map"] = (
            SCRATCH, "map_geography", ("source_system", "source_code", "geography_key"), SOURCE)
        summary = observations.run(["--source", SOURCE, "--trial", SCRATCH, "--only", SW, "--minutes", "30",
                                    "--workers", "1"])
        for name in ("observations", "series", "measures", "geography"):
            con.register(f"g_{name}", cat.load_table((SCRATCH, f"{SOURCE}_{name}")).scan().to_arrow())
        try:
            rejected = cat.load_table((SCRATCH, "observations_rejected")).scan().to_arrow().to_pylist()
        except Exception:  # noqa: BLE001
            rejected = []
        expected = n(f"select count(*) from {SW} where ari_events_status = 'ok' and ari_events is not null")
        gold_stats = {
            "builder": {k: v for k, v in summary.items() if len(str(v)) < 300},
            "silver_rows_written": silver_rows,
            "rows": n("select count(*) from g_observations"),
            "expected_rows": expected,
            "series": n("select count(*) from g_series"),
            "measures": n("select string_agg(measure_key || ' ' || frequency || ' ' || unit_key, '; ') "
                          "from g_measures"),
            "dup_series_date": n("select count(*) from (select 1 from g_observations group by series_key, date_key "
                                 "having count(*) > 1)"),
            "frequencies": n("select string_agg(distinct frequency, ',') from g_observations"),
            "date_keys_not_monday": n("select count(*) from g_observations where isodow(date_key) <> 1"),
            "date_range": n("select min(date_key) || '..' || max(date_key) from g_observations"),
            "unmatched_geography": n("select count(*) from g_observations where geography_key = '_X'"),
            "geography_rows": n("select count(*) || ' codes, ' || count(distinct geography_key) || ' areas' "
                                "from g_geography"),
            "map_rows": n("select count(*) from map_geography"),
            "null_values": n("select count(*) from g_observations where value is null"),
            "zero_values": n("select count(*) from g_observations where value = 0"),
            "total_series": n("select count(*) from g_series where is_total"),
            "rejected": [{k: str(v)[:160] for k, v in r.items()} for r in rejected][:3],
        }
        gold_ok = summary.get("result") == "complete" and gold_stats["rows"] == expected and not rejected \
            and not gold_stats["dup_series_date"] and not gold_stats["unmatched_geography"] \
            and gold_stats["frequencies"] == "W" and not gold_stats["date_keys_not_monday"]
        annotate("notice" if gold_ok else "error", "cez_ari trial gold (per block)", gold_stats)
        j = "from g_observations o join g_series s using (series_key)"
        spot = {
            "poland_peak_week": n(f"select o.period_label || ' ' || sum(o.value)::bigint {j} group by 1 "
                                  f"order by sum(o.value) desc limit 1"),
            "poland_low_week": n(f"select o.period_label || ' ' || sum(o.value)::bigint {j} group by 1 "
                                 f"order by sum(o.value) limit 1"),
            "poland_2024_02": n("select sum(value)::bigint from g_observations where period_label = '2024-02'"),
            "warszawa_1465_2024_02": n("select sum(value)::bigint || ' (' || count(*) || ' age groups) ' || "
                                       "min(geography_key) from g_observations where period_label = '2024-02' and "
                                       "geography_key = (select geography_key from map_geography "
                                       "where source_code = '1465')"),
            "largest_cell": n(f"select o.value::bigint || ' ' || o.period_label || ' ' || s.breakdown_json || ' ' || "
                              f"o.geography_key {j} order by o.value desc limit 1"),
        }
        annotate("notice", "cez_ari trial values (Poland)", spot)
    finally:
        os.environ["GITHUB_ACTIONS"] = "true"


def render(path: Path, tables: dict[str, str]) -> str:
    text = re.sub(r"\{\{ config\(.*?\) \}\}", "", path.read_text(), flags=re.S)
    return jinja2.Environment().from_string(text).render(source=lambda s, t: tables[t], ref=lambda m: tables[m])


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
    return con.sql(f"select * from ({render(path, tables)}) limit 8").fetchall()


def write_table(cat, client, con, relation: str, ident: tuple[str, str]) -> int:
    """A DuckDB relation as one Parquet file under the scratch prefix, registered in an unpartitioned scratch table."""
    import io

    import pyarrow.parquet as pq
    from pyiceberg.schema import Schema
    from pyiceberg.types import NestedField

    arrow = con.sql(f"select * from {relation}").to_arrow_table()
    alias = {"TIMESTAMP WITH TIME ZONE": "TIMESTAMPTZ"}
    columns = [(r[0], alias.get(r[1], r[1])) for r in con.sql(f"describe {relation}").fetchall()]
    buf = io.BytesIO()
    pq.write_table(arrow, buf)
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    key = f"{SCRATCH}/silver/{ident[1]}/{ident[1]}-trial.parquet"
    client.put_object(Bucket=bucket, Key=key, Body=buf.getvalue())
    try:
        cat.create_namespace(SCRATCH)
    except Exception:  # noqa: BLE001  created by the Bronze load
        pass
    schema = Schema(*[NestedField(i, c, bf.TYPES[k], required=False) for i, (c, k) in enumerate(columns, start=1)])
    table = cat.create_table(ident, schema=schema)
    with table.transaction() as tx:
        tx.set_properties(**{"schema.name-mapping.default": table.schema().name_mapping.model_dump_json()})
    cat.load_table(ident).add_files([f"s3://{bucket}/{key}"])
    return arrow.num_rows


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
            codes.append(quiet(landing.extract, 30, landing_root=LAND))
            seconds.append(round(time.monotonic() - t0))
            states.append(landed_state(client, land_bucket))
        held = landing.held(LAND)
        verify_rc = quiet(bulk_file.main, SOURCE, "verify", landing_root=LAND, specs=[{"entity": e} for e in held])
        specs, summary = landing.discover()
        files = [k for k, _ in states[0] if not k.endswith(".receipt.json")]
        receipts = [r for e in held for r in bulk_file.landed(client, land_bucket, bulk_file.prefix(SOURCE, e, LAND))]
        raw = b""
        if files:
            raw = client.get_object(Bucket=land_bucket, Key=files[0])["Body"].read()
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "not utf-8 (cp1250 path)"
        landing_stats = {
            "files": len(files),
            "bytes": sum(s for k, s in states[0] if not k.endswith(".receipt.json")),
            "exit_codes": codes,
            "seconds": seconds,
            "verify_exit": verify_rc,
            "second_run_unchanged": states[0] == states[1],
            "objects_after_runs": [len(s) for s in states],
            "held": sorted(held),
            "newest": summary["newest"],
            "csv_resources": summary["csv_resources"],
            "other_resources": summary["other_resources"][:6],
            "versions": sorted({(r["entity"], r["version_token"], r["source_url"][-60:]) for r in receipts}),
            "encoding": encoding,
            "header": raw.split(b"\n", 1)[0][:120].decode("ascii", "replace"),
            "data_lines": raw.count(b"\n") - 1 if raw else 0,
        }
        ok = not any(codes) and len(held) == 1 and states[0] == states[1] and len(files) == 1
        annotate("notice" if ok else "error", "cez_ari trial landing", landing_stats)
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
        numeric = "'^[0-9]+$'"
        bronze_stats = {
            "rows": rows.num_rows,
            "files": n("select count(distinct raw_sha256) from b"),
            "weeks": n("select count(distinct rok_tydzien) || ' ' || min(rok_tydzien) || '..' || max(rok_tydzien) "
                       "from b"),
            "seasons": n("select string_agg(sezon || '=' || c, ' ' order by sezon) from (select sezon, count(*) c "
                         "from b group by 1)"),
            "season_week_range": n("select min(cast(tydzien_sezonu as int)) || '..' || "
                                   "max(cast(tydzien_sezonu as int)) from b"),
            "age_groups": n("select string_agg(grupa_wiekowa || '=' || c, ' ' order by grupa_wiekowa) from (select "
                            "grupa_wiekowa, count(*) c from b group by 1)"),
            "teryt_distinct": n("select count(distinct teryt_pow) from b"),
            "teryt_len": n("select string_agg(l || '=' || c, ' ') from (select length(trim(teryt_pow)) l, "
                           "count(distinct teryt_pow) c from b group by 1)"),
            "rows_per_week": n("select min(c) || '..' || max(c) from (select rok_tydzien, count(*) c from b group "
                               "by 1)"),
            "empty_or_null": n("select count(*) from b where coalesce(trim(sezon), '') = '' or coalesce(trim("
                               "tydzien_sezonu), '') = '' or coalesce(trim(rok_tydzien), '') = '' or coalesce(trim("
                               "grupa_wiekowa), '') = '' or coalesce(trim(teryt_pow), '') = '' or coalesce(trim("
                               "lb_zdarzen_med_ari), '') = '' or coalesce(trim(lb_zdarzen_med), '') = ''"),
            "non_numeric_ari": n(f"select count(*) || ' ' || coalesce(string_agg(distinct trim(lb_zdarzen_med_ari), "
                                 f"'|'), '') from b where not regexp_matches(trim(lb_zdarzen_med_ari), {numeric})"),
            "non_numeric_all": n(f"select count(*) || ' ' || coalesce(string_agg(distinct trim(lb_zdarzen_med), '|'),"
                                 f" '') from b where not regexp_matches(trim(lb_zdarzen_med), {numeric})"),
            "zeros_ari_all": n("select count(*) filter (where trim(lb_zdarzen_med_ari) = '0') || '/' || count(*) "
                               "filter (where trim(lb_zdarzen_med) = '0') from b"),
            "rejected": [(x.get("entity"), (x.get("error") or "")[:300]) for x in rejected],
            "second_run_unchanged": snapshots[0] == snapshots[1],
        }
        annotate("notice" if not rejected and snapshots[0] == snapshots[1] else "error", "cez_ari trial bronze",
                 bronze_stats)

        con.sql(f"create table {SW} as " + render(ROOT / f"warehouse/models/silver/{SOURCE}/{SW}.sql", {ROWS: "b"}))
        failures = yml_tests(con, n, ROOT / f"warehouse/models/silver/{SOURCE}/_{SOURCE}.yml")
        complete = run_test(con, ROOT / f"warehouse/tests/{SW}_complete.sql", {SW: SW})
        failures[f"{SW} complete"] = len(complete)
        missing = run_test(con, ROOT / f"warehouse/tests/{SOURCE}_entities_in_silver.sql", {ROWS: "b", SW: SW})
        failures["entities_in_silver"] = len(missing)
        silver_stats = {
            "rows": n(f"select count(*) from {SW}"),
            "weeks": n(f"select count(distinct week_start) || ' ' || min(week_start) || '..' || max(week_start) "
                       f"from {SW}"),
            "labels": n(f"select min(period_label) || '..' || max(period_label) from {SW}"),
            "powiats": n(f"select count(distinct area_code) from {SW}"),
            "padded_codes": n(f"select count(distinct area_code) || ' codes, ' || count(*) || ' rows' from {SW} "
                              f"where area_code <> area_code_published"),
            "age_groups": n(f"select count(distinct age_group) from {SW}"),
            "age_mapped": n(f"select coalesce(string_agg(age_group_published || '->' || age_group || '=' || c, ' '), "
                            f"'none') from (select age_group_published, age_group, count(*) c from {SW} where "
                            f"age_group <> age_group_published group by all)"),
            "status": n(f"select string_agg(ari_events_status || '/' || all_events_status || '=' || c, ' ') from ("
                        f"select ari_events_status, all_events_status, count(*) c from {SW} group by all)"),
            "zeros_ari_all": n(f"select count(*) filter (where ari_events = 0) || '/' || count(*) filter (where "
                               f"all_events = 0) from {SW}"),
            "ari_gt_all": n(f"select count(*) from {SW} where ari_events > all_events"),
            "max_ari_cell": n(f"select ari_events || ' ' || area_code || ' ' || period_label || ' ' || age_group from "
                              f"{SW} order by ari_events desc limit 1"),
            "max_all_cell": n(f"select max(all_events) from {SW}"),
            "season_week_max": n(f"select max(season_week) from {SW}"),
            "absent_cells": n(f"with a as (select w.period_label, g.age_group, p.area_code from (select distinct "
                              f"period_label from {SW}) w cross join (select distinct age_group from {SW}) g cross "
                              f"join (select distinct area_code from {SW}) p), m as (select a.* from a anti join {SW} s"
                              f" on s.period_label = a.period_label and s.age_group = a.age_group and s.area_code = "
                              f"a.area_code) select count(*) || ': ' || coalesce(string_agg(period_label || ' ' || "
                              f"age_group || ' x' || c, ', ' order by period_label, age_group), '') from (select "
                              f"period_label, age_group, count(*) c from m group by all)"),
            "absent_cells_total": n(f"select count(distinct period_label) * 6840 - count(*) from {SW}"),
            "complete_fail": [list(map(str, r)) for r in complete[:6]],
            "missing_entities": [list(map(str, r)) for r in missing[:3]],
            "tests_run": len(failures),
            "test_failures": {k: v for k, v in failures.items() if v} or "none",
        }
        annotate("notice" if not any(failures.values()) else "error", "cez_ari trial silver", silver_stats)

        geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
        con.register("geo", geo)
        macro = (ROOT / f"warehouse/macros/sources/{SOURCE}.sql").read_text()
        body = macro.split(f"{{% macro poc_geography__{SOURCE}() %}}")[1].split("{% endmacro %}")[0]
        con.sql(f"create table poc_map_geography as with {body} select source_system, source_code, geography_key "
                f"from {SOURCE}")
        con.sql(f"create table {GM} as " + render(ROOT / f"warehouse/models/gold/{GM}.sql",
                                                  {SW: SW, "poc_map_geography": "poc_map_geography"}))
        gold_failures = yml_tests(con, n, ROOT / f"warehouse/models/gold/_{SOURCE}.yml")
        series = "measure_key || '|' || geography_key || '|' || breakdown_json"
        gold_stats = {
            "rows": n(f"select count(*) from {GM}"),
            "per_measure": n(f"select string_agg(measure_key || ' ' || frequency || ' ' || unit_code || '=' || c, '; ')"
                             f" from (select measure_key, frequency, unit_code, count(*) c from {GM} group by all)"),
            "series": n(f"select count(distinct {series}) from {GM}"),
            "dup_series_date": n(f"select count(*) from (select 1 from {GM} group by {series}, date_key "
                                 f"having count(*) > 1)"),
            "frequencies_per_measure_max": n(f"select max(c) from (select measure_key, count(distinct frequency) c "
                                             f"from {GM} group by 1)"),
            "date_keys_not_monday": n(f"select count(*) from {GM} where isodow(date_key) <> 1"),
            "unmatched_geography": n(f"select count(*) from {GM} where geography_key = '_X'"),
            "unmatched_codes": n(f"select coalesce(string_agg(geography_source_code || '=' || c, ' '), 'none') from ("
                                 f"select geography_source_code, count(*) c from {GM} where geography_key = '_X' "
                                 f"group by 1)"),
            "map_rows": n("select count(*) from poc_map_geography"),
            "geography_keys": n(f"select count(distinct geography_key) || ' e.g. ' || min(geography_key) from {GM}"),
            "date_range": n(f"select min(date_key) || '..' || max(date_key) from {GM}"),
            "null_values": n(f"select count(*) from {GM} where value is null"),
            "zero_values": n(f"select count(*) from {GM} where value = 0"),
            "max_value": n(f"select max(value) from {GM}"),
            "is_total_true": n(f"select count(*) from {GM} where is_total"),
            "test_failures": {k: v for k, v in gold_failures.items() if v} or "none",
        }
        bad = any(gold_failures.values()) or gold_stats["dup_series_date"]
        annotate("error" if bad else "notice", "cez_ari trial gold", gold_stats)
        spot = {
            "poland_peak_week": n(f"select period_label || ' (' || min(date_key) || ') ' || sum(value)::bigint from "
                                  f"{GM} group by period_label order by sum(value) desc limit 1"),
            "poland_low_week": n(f"select period_label || ' ' || sum(value)::bigint from {GM} group by period_label "
                                 f"order by sum(value) limit 1"),
            "poland_2024_02_ari_all": n(f"select sum(ari_events) || ' / ' || sum(all_events) from {SW} where "
                                        f"period_label = '2024-02'"),
            "poland_2023_02_by_age_top3": n(f"select string_agg(a || '=' || s, ' ') from (select "
                                            f"json_extract_string(breakdown_json, '$.age_group') a, sum(value)::bigint"
                                            f" s from {GM} where period_label = '2023-02' group by 1 order by 2 desc "
                                            f"limit 3)"),
            "poland_season_totals": n(f"select string_agg(season || '=' || s, ' ' order by season) from (select season,"
                                      f" sum(ari_events)::bigint s from {SW} group by 1)"),
            "warszawa_1465_2024_02": n(f"select sum(value)::bigint || ' (' || count(*) || ' age groups) ' || "
                                       f"min(geography_key) from {GM} where geography_source_code = '1465' and "
                                       f"period_label = '2024-02'"),
            "powiat_0201_2024_02_0_4": n(f"select string_agg(geography_key || ' ' || value::bigint, ' ') from {GM} "
                                         f"where geography_source_code = '0201' and period_label = '2024-02' and "
                                         f"breakdown_json = '{{\"age_group\":\"0-4\"}}'"),
            "share_ari_in_all_2024_02_pct": n(f"select round(100.0 * sum(ari_events) / sum(all_events), 1) from {SW}"
                                              f" where period_label = '2024-02'"),
        }
        annotate("notice", "cez_ari trial values (Poland)", spot)
        src = list(csv.DictReader((ROOT / f"warehouse/seed_rows/source/{SOURCE}.csv").open()))
        lic = {r["licence_key"]: r for f in (ROOT / "warehouse/seed_rows/licence").glob("*.csv")
               for r in csv.DictReader(f.open())}
        units = {r["unit_key"]: r for f in (ROOT / "warehouse/seed_rows/unit").glob("*.csv")
                 for r in csv.DictReader(f.open())}
        umap = list(csv.DictReader((ROOT / f"warehouse/seed_rows/unit_map/{SOURCE}.csv").open()))
        kpis = list(csv.DictReader((ROOT / f"warehouse/seed_rows/kpi/{SOURCE}.csv").open()))
        annotate("notice", "cez_ari trial catalogue", {
            "source_rows": [(r["source_key"], r["register_id"], r["licence_key"]) for r in src],
            "licence_row": lic.get(src[0]["licence_key"], "MISSING"),
            "unit_map": [(u["unit_code"], u["unit_key"], u["unit_key"] in units) for u in umap],
            "kpi": [(k["kpi_key"], k["unit_key"], k["subgroup_key"], k["frequency_default"], k["status"]) for k in kpis],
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
        annotate("notice", "cez_ari trial cleanup", {"objects_removed": removed, "tables_dropped": dropped,
                                                     "objects_left": left})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
