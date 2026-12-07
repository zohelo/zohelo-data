"""Dev probe for #1192: the not_null (warn) test on silver.teryt_simc.has_common_name, and whether the TERYT Gold
tables are in production.

Usage: python -m dev.teryt_mz_test_probe

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of teryt_simc and its has_common_name test (catalog metadata only)
  build    teryt_simc from production Bronze into local DuckDB; run the compiled test on it (expect 0 failures);
           run it again on a copy with one MZ code other than '0'/'1' (expect 1 failure, so the test bites)
  prod     MZ values in Bronze (newest SIMC file); rows of production silver.teryt_simc, gold.teryt_locality,
           gold.build_gus_teryt (or that they do not exist), with their newest snapshot time

Output: at most 3 annotations.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time

import duckdb

from ingestion.common import r2

ROOT = Path(__file__).resolve().parent.parent
TEST = "not_null_teryt_simc_has_common_name"


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET memory_limit = '10GB'")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    endpoint = r2.req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [r2.req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [r2.req("STORAGE_WRITE_ACCESS_KEY"), r2.req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?)",
        [r2.req("STORAGE_LAKEHOUSE_CATALOG_NAME"), r2.req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    return con


def compiled() -> tuple[str, str, str]:
    proc = subprocess.run(
        ["dbt", "compile", "--profiles-dir", ".", "--target", "prod", "--select", "teryt_simc", TEST],
        cwd=ROOT / "warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("dbt compile failed: " + proc.stdout[-2500:])
    manifest = json.loads((ROOT / "warehouse/target/manifest.json").read_text())
    model = test = None
    for n in manifest["nodes"].values():
        if n.get("resource_type") == "model" and n["name"] == "teryt_simc":
            model = n
        if n.get("resource_type") == "test" and n["name"] == TEST:
            test = n
    if model is None or test is None:
        raise RuntimeError("teryt_simc or its has_common_name test not in the manifest")
    if test["config"].get("severity", "").lower() != "warn":
        raise RuntimeError("the test is not severity warn")
    return model["compiled_code"], test["compiled_code"], model["relation_name"]


def q(con, sql: str):
    return [[str(x) for x in r] for r in con.execute(sql).fetchall()]


def main() -> int:
    t0 = time.monotonic()
    rep: dict = {}
    problems: list[str] = []
    model_sql, test_sql, relation = compiled()
    if relation not in test_sql:
        raise RuntimeError(f"{relation} not in the compiled test")
    con = connect()

    rep["bronze_mz"] = q(
        con,
        "select source_version, mz, count(*) from r2.bronze.teryt_records where entity = 'SIMC_Urzedowy' "
        "and source_version = (select max(source_version) from r2.bronze.teryt_records "
        "where entity = 'SIMC_Urzedowy') group by all order by all",
    )
    con.execute("create table simc as " + model_sql)
    rep["silver_rows"] = q(con, "select count(*) from simc")[0][0]
    rep["has_common_name"] = q(con, "select has_common_name, count(*) from simc group by 1 order by 1")
    rep["test_failures"] = q(con, f"select count(*) from ({test_sql.replace(relation, 'simc')})")[0][0]
    con.execute(
        "create table simc_bad as (select * from simc) union all "
        "(select * replace ('9999999' as simc_code, null::boolean as has_common_name) from simc limit 1)"
    )
    rep["test_failures_bad_copy"] = q(con, f"select count(*) from ({test_sql.replace(relation, 'simc_bad')})")[0][0]

    prod = {}
    for table in ("silver.teryt_simc", "gold.teryt_locality", "gold.build_gus_teryt"):
        try:
            rows = q(con, f"select count(*) from r2.{table}")[0][0]
            try:
                snap = q(con, f"select max(timestamp_ms) from iceberg_snapshots(r2.{table})")[0][0]
            except duckdb.Error as exc:
                snap = "snapshot time not read: " + str(exc)[:80]
            prod[table] = {"rows": rows, "newest_snapshot": snap}
        except duckdb.Error as exc:
            prod[table] = "not in production: " + str(exc)[:120]
    rep["production"] = prod
    rep["seconds"] = round(time.monotonic() - t0)

    if rep["test_failures"] != "0":
        problems.append("the test fails on today's Silver")
    if rep["test_failures_bad_copy"] != "1":
        problems.append("the test does not catch a null has_common_name")
    prod_silver = prod.get("silver.teryt_simc")
    if not isinstance(prod_silver, dict) or prod_silver["rows"] != rep["silver_rows"]:
        problems.append("local teryt_simc rows differ from production silver.teryt_simc")
    rep["problems"] = problems
    print(json.dumps(rep, indent=2, default=str))
    keys = ("silver_rows", "has_common_name", "test_failures", "test_failures_bad_copy", "seconds", "problems")
    annotate("error" if problems else "notice", "teryt mz test probe: summary", {k: rep[k] for k in keys})
    annotate("notice", "teryt mz test probe: bronze MZ", rep["bronze_mz"])
    annotate("notice", "teryt mz test probe: production tables", prod)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
