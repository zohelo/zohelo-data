"""Dev trial for Gold P1 PR 1 (#3610), read-only: compare gold.bridge_kpi_measure (new model, compiled SQL in
dev/p1_sql/bridge.sql) with poc_measure_units() over gold.concept_measures (today's rule) on production Gold, check
dim_measure.kpi_keys (new column) against the bridge pairs, and run the two unit tests on the bridge. Writes nothing
to R2; output to annotations and DEV_OUTPUT_DIR. Deleted before merge."""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb

from ingestion.common import r2

SQL = Path(__file__).parent / "p1_sql"


def note(level: str, title: str, text: str) -> None:
    print(f"::{level} title={title}::{text.replace(chr(10), '%0A')}", flush=True)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    endpoint = r2.req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [r2.req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [r2.req("STORAGE_WRITE_ACCESS_KEY"), r2.req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?, READ_ONLY)",
        [r2.req("STORAGE_LAKEHOUSE_CATALOG_NAME"), r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    return con


def main() -> None:
    con = connect()
    out = Path(os.environ.get("DEV_OUTPUT_DIR", "/tmp/dev-output"))
    out.mkdir(parents=True, exist_ok=True)
    # Snapshot the inputs once into local tables so every comparison reads the same rows.
    for table in ("kpi", "kpi_measure", "unit", "unit_map", "dim_measure", "concept_measures"):
        con.execute(f'create table l_{table} as select * from "r2"."gold"."{table}"')

    def local(sql: str) -> str:
        for table in ("kpi_measure", "kpi", "unit_map", "unit", "dim_measure", "concept_measures"):
            sql = sql.replace(f'"r2"."gold"."{table}"', f"l_{table}")
        return sql

    con.execute("create table new as " + local((SQL / "bridge.sql").read_text()))
    con.execute("create table old as " + local((SQL / "old_units.sql").read_text()))
    con.execute("create table keys as " + local((SQL / "kpikeys.sql").read_text()))
    report: dict = {}
    report["rows"] = {
        "new": con.execute("select count(*) from new").fetchone()[0],
        "old": con.execute("select count(*) from old").fetchone()[0],
        "old_pairs": con.execute("select count(*) from (select distinct concept_key, measure_key from old)").fetchone()[0],
        "concept_measures": con.execute("select count(*) from l_concept_measures").fetchone()[0],
    }
    report["new_duplicate_pairs"] = con.execute(
        "select count(*) from (select kpi_key, measure_key from new group by all having count(*) > 1)"
    ).fetchone()[0]
    report["old_duplicate_pairs"] = con.execute(
        "select concept_key, measure_key, count(*) n, list(target_unit_key), list(ratio) from old group by all "
        "having count(*) > 1 order by all"
    ).fetchall()
    report["cm_duplicate_pairs"] = con.execute(
        "select concept_key, measure_key, count(*) from l_concept_measures group by all having count(*) > 1 order by all"
    ).fetchall()
    report["pairs_only_new"] = con.execute(
        "select kpi_key, measure_key from new except select concept_key, measure_key from old order by all"
    ).fetchall()
    report["pairs_only_old"] = con.execute(
        "select concept_key, measure_key from old except select kpi_key, measure_key from new order by all"
    ).fetchall()
    report["value_differences"] = con.execute(
        """
        select n.kpi_key, n.measure_key, n.target_unit_key, o.target_unit_key, n.source_unit_key, o.source_unit_key,
            n.ratio, o.ratio
        from new as n
        inner join old as o on n.kpi_key = o.concept_key and n.measure_key = o.measure_key
        where n.target_unit_key is distinct from o.target_unit_key
            or n.source_unit_key is distinct from o.source_unit_key
            or n.ratio is distinct from o.ratio
            or n.unit_code is distinct from o.unit_code
        order by all
        """
    ).fetchall()
    report["kpi_keys_vs_bridge"] = con.execute(
        """
        with d as (select measure_key, unnest(string_split(trim(kpi_keys, '|'), '|')) as kpi_key from keys)
        select count(*) from (
            (select measure_key, kpi_key from d except select measure_key, kpi_key from new)
            union all (select measure_key, kpi_key from new except select measure_key, kpi_key from d))
        """
    ).fetchone()[0]
    report["measures_with_kpi_keys"] = con.execute("select count(*) from keys").fetchone()[0]
    report["ratios_not_1"] = con.execute(
        "select count(*) from new where ratio is not null and ratio <> 1"
    ).fetchone()[0]
    for name in ("test_base", "test_unmapped"):
        sql = (SQL / f"{name}.sql").read_text().replace('"r2"."gold"."bridge_kpi_measure"', "new")
        sql = "\n".join(line for line in sql.splitlines() if "config(" not in line)
        report[name] = con.execute(f"select count(*) from ({sql})").fetchone()[0]
    (out / "p1_bridge.json").write_text(json.dumps(report, indent=1, default=str))
    summary = {k: (v if not isinstance(v, list) else f"{len(v)} rows") for k, v in report.items()}
    note("notice", "p1 bridge summary", json.dumps(summary, default=str))
    for key in ("pairs_only_new", "pairs_only_old", "value_differences", "old_duplicate_pairs", "cm_duplicate_pairs"):
        if report[key]:
            note("warning", key, json.dumps(report[key][:40], default=str)[:3500])


if __name__ == "__main__":
    main()
