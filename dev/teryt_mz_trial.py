"""Dev trial for #1192 follow-ups: MZ as has_common_name and Bronze source_version in gold.teryt_locality.

Usage: python -m dev.teryt_mz_trial

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of teryt_simc, teryt_locality and poc_map_geography (catalog metadata only)
  build    teryt_simc from production Bronze into local DuckDB, the map, then teryt_locality on both
  checks   MZ values in Bronze (newest SIMC file), has_common_name counts, source_version against Bronze and
           Landing-style format, rows and keys against production silver.teryt_simc, every other column equal to
           production silver.teryt_simc and (if built) gold.teryt_locality, spot rows

Output: at most 4 annotations.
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
MODELS = ("teryt_simc", "teryt_locality", "poc_map_geography")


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


def compiled() -> dict:
    proc = subprocess.run(
        ["dbt", "compile", "--profiles-dir", ".", "--target", "prod", "--select", *MODELS],
        cwd=ROOT / "warehouse",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("dbt compile failed: " + proc.stdout[-2500:])
    manifest = json.loads((ROOT / "warehouse/target/manifest.json").read_text())
    out = {
        n["name"]: {"sql": n["compiled_code"], "relation": n["relation_name"], "deps": n["depends_on"]["nodes"]}
        for n in manifest["nodes"].values()
        if n.get("resource_type") == "model" and n["name"] in MODELS
    }
    seeds = {}
    for dep in out["poc_map_geography"]["deps"]:
        node = manifest["nodes"].get(dep, {})
        if node.get("resource_type") == "seed":
            seeds[node["name"]] = {"relation": node["relation_name"], "path": str(ROOT / "warehouse" / node["original_file_path"])}
    out["_seeds"] = seeds
    return out


def q(con, sql: str):
    return con.execute(sql).fetchall()


def main() -> int:
    t0 = time.monotonic()
    rep: dict = {}
    problems: list[str] = []
    m = compiled()
    con = connect()

    rep["bronze_mz"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select source_version, mz, count(*) from r2.bronze.teryt_records where entity = 'SIMC_Urzedowy' "
            "and source_version = (select max(source_version) from r2.bronze.teryt_records "
            "where entity = 'SIMC_Urzedowy') group by all order by all",
        )
    ]
    con.execute("create table simc as " + m["teryt_simc"]["sql"])
    map_sql = m["poc_map_geography"]["sql"]
    rep["seeds_local"] = []
    for name, seed in m["_seeds"].items():
        try:
            con.execute(f"select 1 from {seed['relation']} limit 0")
        except duckdb.Error:
            # a seed merged to main but not yet built in production: read it from the branch's CSV
            con.execute(f"create table seed_{name} as select * from read_csv(?, header = true)", [seed["path"]])
            map_sql = map_sql.replace(seed["relation"], f"seed_{name}")
            rep["seeds_local"].append(name)
    con.execute("create table map_geo as " + map_sql)
    sql = m["teryt_locality"]["sql"]
    for name, local in (("teryt_simc", "simc"), ("poc_map_geography", "map_geo")):
        if m[name]["relation"] not in sql:
            raise RuntimeError(f"{m[name]['relation']} not in the compiled teryt_locality")
        sql = sql.replace(m[name]["relation"], local)
    con.execute("create table ent as " + sql)

    rep["silver_rows"] = q(con, "select count(*), count(distinct simc_code) from simc")[0]
    rep["prod_silver_rows"] = q(con, "select count(*) from r2.silver.teryt_simc")[0][0]
    rep["gold_rows"] = q(con, "select count(*), count(distinct simc_code) from ent")[0]
    rep["has_common_name"] = [
        [str(x) for x in r] for r in q(con, "select has_common_name, count(*) from ent group by 1 order by 1")
    ]
    rep["source_version"] = [
        [str(x) for x in r]
        for r in q(con, "select source_version, catalogue_date, count(*) from ent group by all order by all")
    ]
    rep["source_version_nulls"] = q(con, "select count(*) from ent where source_version is null")[0][0]
    rep["source_version_vs_bronze"] = q(
        con,
        "select count(*) from ent where source_version not in (select distinct source_version "
        "from r2.bronze.teryt_records where entity = 'SIMC_Urzedowy')",
    )[0][0]
    cols = "simc_code, parent_simc_code, gmina_terc_code, locality_type_code, name_pl, state_date, catalogue_date, raw_sha256"
    rep["silver_diff_vs_prod"] = q(
        con,
        f"select count(*) from ((select {cols} from simc except select {cols} from r2.silver.teryt_simc) "
        f"union all (select {cols} from r2.silver.teryt_simc except select {cols} from simc))",
    )[0][0]
    try:
        gcols = (
            "simc_code, name_pl, locality_type_code, parent_simc_code, gmina_terc_code, gmina_key, powiat_key, "
            "voivodeship_key, state_date, catalogue_date, source_version, raw_sha256"
        )
        rep["gold_prod_rows"] = q(con, "select count(*) from r2.gold.teryt_locality")[0][0]
        rep["gold_diff_vs_prod"] = q(
            con,
            f"select count(*) from ((select {gcols} from ent except select {gcols} from r2.gold.teryt_locality) "
            f"union all (select {gcols} from r2.gold.teryt_locality except select {gcols} from ent))",
        )[0][0]
        rep["prod_independent_name"] = q(
            con, "select is_independent_name, count(*) from r2.gold.teryt_locality group by 1"
        )
    except duckdb.Error as exc:
        rep["gold_prod"] = "not built in production: " + str(exc)[:160]
    rep["spot"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select simc_code, name_pl, locality_type_code, has_common_name, gmina_key, source_version from ent "
            "where simc_code in ('0918123', '0950463', '0986283') order by 1",
        )
    ]
    rep["seconds"] = round(time.monotonic() - t0)

    if rep["gold_rows"][0] != rep["prod_silver_rows"] or rep["gold_rows"][1] != rep["gold_rows"][0]:
        problems.append("rows or keys differ from production silver.teryt_simc")
    if rep["source_version_nulls"] or rep["source_version_vs_bronze"]:
        problems.append("source_version null or not a Bronze version")
    if rep["silver_diff_vs_prod"]:
        problems.append("unchanged Silver columns differ from production")
    if rep.get("gold_diff_vs_prod"):
        problems.append("unchanged Gold columns differ from production")
    rep["problems"] = problems
    print(json.dumps(rep, indent=2, default=str))
    annotate("error" if problems else "notice", "teryt mz trial: summary", {k: rep[k] for k in (
        "gold_rows", "prod_silver_rows", "has_common_name", "source_version", "source_version_vs_bronze",
        "silver_diff_vs_prod", "seeds_local", "seconds", "problems")})  # fmt: skip
    annotate("notice", "teryt mz trial: bronze MZ", rep["bronze_mz"])
    annotate("notice", "teryt mz trial: production gold", {k: rep.get(k) for k in (
        "gold_prod_rows", "gold_diff_vs_prod", "prod_independent_name", "gold_prod")})  # fmt: skip
    annotate("notice", "teryt mz trial: spot rows", rep["spot"])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
