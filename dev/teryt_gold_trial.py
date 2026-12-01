"""Dev trial for the GUS TERYT (PLS-007, gus_teryt) Gold build stage poc_build_gus_teryt (#1192).

Usage: python -m dev.teryt_gold_trial

Read only: nothing is written to R2 (no scratch namespace is needed). Steps:
  compile  `dbt compile --target prod --select poc_build_gus_teryt poc_map_geography` (reads catalog metadata
           only); the compiled SQL of both models is taken from target/manifest.json
  map      the compiled poc_map_geography (with this branch's opendata_org codes) into a local DuckDB table
  build    the compiled poc_build_gus_teryt, its gold.map_geography reference pointed at that local table,
           into a local DuckDB table; production Silver is read through the attached R2 catalog
  checks   rows per block, series, duplicates by series_key x date_key (poc_series_key()), nulls in
           measure_key / date_key / value, totals = sum of breakdown rows per area, unmatched country codes,
           the largest areas, Poland's rows

Output: $DEV_OUTPUT_DIR/teryt_gold_trial.json and at most 8 annotations.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import duckdb

from ingestion.common import r2

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
SERIES_KEY = (
    "measure_key || '|' || geography_key || case when geography_key = '_X' then ':' "
    "|| coalesce(geography_source_code, '') else '' end || '|' || breakdown_json"
)


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET memory_limit = '10GB'")
    con.execute("SET temp_directory = '/tmp/duckdb_trial'")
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
        [
            "dbt", "compile", "--profiles-dir", ".", "--target", "prod",
            "--select", "poc_build_gus_teryt", "poc_map_geography",
        ],
        cwd=ROOT / "warehouse",
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError("dbt compile failed: " + proc.stdout[-2500:])
    manifest = json.loads((ROOT / "warehouse/target/manifest.json").read_text())
    out = {}
    for node in manifest["nodes"].values():
        if node.get("resource_type") == "model" and node["name"] in ("poc_build_gus_teryt", "poc_map_geography"):
            out[node["name"]] = {"sql": node["compiled_code"], "relation": node["relation_name"]}
    return out


def q(con, sql: str):
    return con.execute(sql).fetchall()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    t0 = time.monotonic()
    models = compiled()
    report["relations"] = {k: v["relation"] for k, v in models.items()}
    con = connect()

    report["silver_rows"] = {
        t: q(con, f"select count(*) from r2.silver.{t}")[0][0] for t in ("teryt_terc", "teryt_simc")
    }
    report["silver_versions"] = {
        t: [
            [str(x) for x in r]
            for r in q(
                con,
                f"select catalogue_date, min(state_date), max(state_date), count(distinct raw_sha256), count(*) "
                f"from r2.silver.{t} group by 1 order by 1",
            )
        ]
        for t in ("teryt_terc", "teryt_simc")
    }
    report["bronze_versions"] = [
        list(r)
        for r in q(
            con,
            "select entity, source_version, count(*) from r2.bronze.teryt_records "
            "where entity in ('TERC_Urzedowy', 'SIMC_Urzedowy') group by all order by all",
        )
    ]
    report["null_types"] = {
        "terc_unit_type": q(
            con, "select count(*) from r2.silver.teryt_terc where nullif(trim(unit_type_pl), '') is null"
        )[0][0],
        "simc_rm": q(
            con, "select count(*) from r2.silver.teryt_simc where nullif(trim(locality_type_code), '') is null"
        )[0][0],
    }

    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    report["map_rows_teryt"] = q(con, "select count(*) from map_geo where source_system = 'gus_teryt'")[0][0]
    build_sql = models["poc_build_gus_teryt"]["sql"]
    relation = models["poc_map_geography"]["relation"]
    if relation not in build_sql:
        raise RuntimeError(f"map relation {relation} not found in the compiled build SQL")
    t1 = time.monotonic()
    con.execute("create table build as " + build_sql.replace(relation, "map_geo"))
    report["build_seconds"] = round(time.monotonic() - t1)

    report["rows"] = q(con, "select count(*) from build")[0][0]
    report["per_block"] = {
        r[0]: {"rows": r[1], "series": r[2], "breakdowns": r[3], "date": str(r[4]), "total": r[5]}
        for r in q(
            con,
            f"select block_id, count(*), count(distinct {SERIES_KEY}), count(distinct breakdown_json), "
            "min(date_key), sum(value) filter (where is_total) from build group by 1 order by 1",
        )
    }
    dup = q(con, f"select count(*) from (select {SERIES_KEY}, date_key from build group by all having count(*) > 1)")
    report["duplicates_series_date"] = dup[0][0]
    nulls = q(
        con,
        "select count(*) filter (where measure_key is null), count(*) filter (where date_key is null), "
        "count(*) filter (where value is null) from build",
    )[0]
    report["nulls"] = {"measure_key": nulls[0], "date_key": nulls[1], "value": nulls[2]}
    report["dates"] = [str(r[0]) for r in q(con, "select distinct date_key from build order by 1")]
    mismatch = q(
        con,
        """
        select count(*) from (
            select block_id, geography_key, geography_source_code,
                   sum(value) filter (where is_total) as total, sum(value) filter (where not is_total) as parts
            from build group by all
        ) where total is distinct from parts
        """,
    )[0][0]
    report["total_vs_parts_mismatch"] = mismatch
    report["unmatched"] = [
        list(r)
        for r in q(
            con,
            "select block_id, geography_source_code, sum(value) from build where geography_key = '_X' and is_total "
            "group by all order by 3 desc limit 15",
        )
    ]
    report["top_areas"] = [
        list(r)
        for r in q(
            con,
            "select block_id, geography_key, geography_source_code, value from build where is_total "
            "qualify row_number() over (partition by block_id order by value desc) <= 3 order by 1, 4 desc",
        )
    ]
    report["poland"] = [
        list(r)
        for r in q(
            con,
            "select block_id, breakdown_json, value from build where geography_key = 'PL' "
            "order by block_id, value desc limit 30",
        )
    ]
    report["top_breakdowns"] = [
        list(r)
        for r in q(
            con,
            "select block_id, breakdown_json, sum(value) from build where not is_total group by 1, 2 "
            "qualify row_number() over (partition by block_id order by sum(value) desc) <= 6 order by 1, 3 desc",
        )
    ]
    report["seconds"] = round(time.monotonic() - t0)

    if report["duplicates_series_date"]:
        problems.append("duplicates by series_key x date_key")
    if any(report["nulls"].values()):
        problems.append("null keys or values")
    if mismatch:
        problems.append("totals differ from the sum of their breakdown rows")
    silver_total = sum(report["silver_rows"].values())
    gold_total = q(con, "select sum(value) from build where is_total and geography_source_code = 'PL'")[0][0]
    report["silver_total"] = silver_total
    report["gold_total_counted"] = gold_total
    if silver_total != gold_total:
        problems.append(f"Silver rows {silver_total} != counted at PL {gold_total}")
    # level sums: SIMC gminas, powiats and voivodeships each add up to Poland
    report["simc_level_sums"] = [
        list(r)
        for r in q(
            con,
            "select length(geography_source_code), sum(value), count(*) from build "
            "where block_id = 'simc' and is_total group by 1 order by 1",
        )
    ]
    if any(r[1] != report["silver_rows"]["teryt_simc"] for r in report["simc_level_sums"]):
        problems.append("SIMC level sums differ from Silver rows")
    report["source_version_matches_bronze"] = (
        q(
            con,
            "select count(*) from (select distinct block_id, source_version from build) b "
            "where not exists (select 1 from r2.bronze.teryt_records r where r.source_version = b.source_version "
            "and r.entity = case b.block_id when 'terc' then 'TERC_Urzedowy' else 'SIMC_Urzedowy' end)",
        )[0][0]
        == 0
    )
    if not report["source_version_matches_bronze"]:
        problems.append("source_version not found in Bronze")
    report["problems"] = problems

    (OUT / "teryt_gold_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    level = "error" if problems else "notice"
    annotate(
        level,
        "teryt gold trial: summary",
        {
            k: report[k]
            for k in (
                "rows", "silver_rows", "silver_total", "gold_total_counted", "simc_level_sums", "duplicates_series_date",
                "nulls", "null_types", "source_version_matches_bronze", "dates", "map_rows_teryt", "seconds", "problems",
            )
        },
    )  # fmt: skip
    annotate("notice", "teryt gold trial: per block", report["per_block"])
    annotate(
        "notice",
        "teryt gold trial: silver and bronze versions",
        {"silver": report["silver_versions"], "bronze": report["bronze_versions"]},
    )
    annotate("notice", "teryt gold trial: unmatched countries", report["unmatched"])
    annotate("notice", "teryt gold trial: top areas", report["top_areas"])
    annotate("notice", "teryt gold trial: Poland", report["poland"])
    annotate("notice", "teryt gold trial: top breakdowns", report["top_breakdowns"])
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
