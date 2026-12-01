"""Dev trial for the PIG-PIB CBDG boreholes (PL-ENV-014, pig_boreholes) Gold entity table pig_borehole (#3529).

Usage: python -m dev.pig_borehole_trial

Read only: nothing is written to R2 (no scratch namespace is needed). Steps:
  compile  `dbt compile --target prod` of pig_borehole, poc_map_geography, pig_boreholes_boreholes
  map      the compiled poc_map_geography into a local DuckDB table
  silver   production silver.pig_boreholes_boreholes; if it does not exist yet, main's Silver model built locally
           from production Bronze
  build    the compiled pig_borehole, its map (and if needed Silver) reference pointed at the local tables
  checks   rows against Silver, duplicate and null id_cbdg, nulls in the yml's not_null columns, '_Z'/'_X' per
           level, key shape, counts per powiat/voivodeship against production gold.build_pig_boreholes, spot rows

Output: $DEV_OUTPUT_DIR/pig_borehole_trial.json and at most 6 annotations.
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
MODELS = ("pig_borehole", "poc_map_geography", "pig_boreholes_boreholes")


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET preserve_insertion_order = false")
    con.execute("SET memory_limit = '10GB'")
    con.execute("SET temp_directory = '/tmp/duckdb_trial'")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg; INSTALL spatial; LOAD spatial;")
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
    out = {}
    for node in manifest["nodes"].values():
        if node.get("resource_type") == "model" and node["name"] in MODELS:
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
    con = connect()

    silver_rel = models["pig_boreholes_boreholes"]["relation"]
    try:
        q(con, f"select count(*) from {silver_rel}")
        report["silver_from"] = "production " + silver_rel
        silver = silver_rel
    except duckdb.Error as exc:
        report["silver_from"] = "built from production Bronze (" + str(exc)[:120] + ")"
        con.execute("create table silver_local as " + models["pig_boreholes_boreholes"]["sql"])
        silver = "silver_local"
    report["silver_rows"] = q(con, f"select count(*) from {silver}")[0][0]
    report["silver_versions"] = [
        [str(x) for x in r]
        for r in q(con, f"select snapshot_date, source_version, count(*) from {silver} group by all order by 1")
    ]

    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    report["map_rows_prg"] = q(con, "select count(*) from map_geo where source_system = 'gugik_prg'")[0][0]
    report["map_rows_all"] = q(con, "select count(*) from map_geo")[0][0]
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'gugik_prg' "
        "group by 1 having count(*) > 1)",
    )[0][0]

    sql = models["pig_borehole"]["sql"]
    relation = models["poc_map_geography"]["relation"]
    if relation not in sql or silver_rel not in sql:
        raise RuntimeError("map or Silver relation not found in the compiled SQL")
    sql = sql.replace(relation, "map_geo")
    if silver != silver_rel:
        sql = sql.replace(silver_rel, silver)
    t1 = time.monotonic()
    con.execute("create table ent as " + sql)
    report["build_seconds"] = round(time.monotonic() - t1)

    report["rows"] = q(con, "select count(*) from ent")[0][0]
    report["distinct_id"] = q(con, "select count(distinct id_cbdg) from ent")[0][0]
    report["duplicate_id"] = q(
        con, "select count(*) from (select id_cbdg from ent group by 1 having count(*) > 1)"
    )[0][0]
    cols = ["id_cbdg", "gmina_key", "powiat_key", "voivodeship_key", "point_lon", "point_lat", "snapshot_date"]
    report["nulls"] = dict(
        zip(cols, q(con, "select " + ", ".join(f"count(*) filter (where {c} is null)" for c in cols) + " from ent")[0],
            strict=True)
    )  # fmt: skip
    levels = {}
    for lvl in ("gmina", "powiat", "voivodeship"):
        levels[lvl] = dict(
            zip(
                ["terc", "_Z", "_X"],
                q(
                    con,
                    f"select count(*) filter (where {lvl}_key like 'TERC:%'), count(*) filter (where {lvl}_key = '_Z'), "
                    f"count(*) filter (where {lvl}_key = '_X') from ent",
                )[0],
                strict=True,
            )
        )
    report["levels"] = levels
    report["key_shape_errors"] = q(
        con,
        "select count(*) from ent where gmina_key like 'TERC:%' and (gmina_key <> 'TERC:' || gmina_teryt_code "
        "or (powiat_key like 'TERC:%' and powiat_key <> 'TERC:' || substr(gmina_teryt_code, 1, 4)) "
        "or (voivodeship_key like 'TERC:%' and voivodeship_key <> 'TERC:' || substr(gmina_teryt_code, 1, 2)))",
    )[0][0]
    report["gmina_border_points"] = q(
        con, "select count(*) from ent where gmina_key = '_Z' and powiat_key <> '_Z'"
    )[0][0]
    report["outside_every_gmina"] = q(
        con, "select count(*) from ent where gmina_key = '_Z' and powiat_key = '_Z' and voivodeship_key = '_Z'"
    )[0][0]
    report["unmatched_codes"] = [
        list(r)
        for r in q(con, "select gmina_teryt_code, count(*) from ent where gmina_key = '_X' group by 1 order by 2 desc limit 10")
    ]
    report["name_vs_key_voivodeship"] = [
        list(r)
        for r in q(
            con,
            f"""
            select count(*) filter (where s.voivodeship_name is null), count(*) filter (where e.voivodeship_key = '_Z'),
                   count(*) filter (where s.voivodeship_name is not null and e.voivodeship_key like 'TERC:%')
            from ent as e join {silver} as s using (id_cbdg)
            """,
        )
    ]
    report["purposes"] = [
        list(r) for r in q(con, "select drilling_purpose, count(*) from ent group by 1 order by 2 desc limit 12")
    ]
    report["dates"] = [
        [str(x) for x in r] for r in q(con, "select snapshot_date, source_version, count(*) from ent group by all")
    ]
    # the same boreholes as the build stage counts: total per powiat and voivodeship in production build_pig_boreholes
    try:
        cmp = q(
            con,
            """
            with b as (
                select geography_source_code as code, value from r2.gold.build_pig_boreholes
                where is_total and geography_source_code <> 'PL'
            ),
            e as (
                select substr(powiat_key, 6) as code, count(*) as n from ent where powiat_key like 'TERC:%' group by 1
                union all
                select substr(voivodeship_key, 6), count(*) from ent where voivodeship_key like 'TERC:%' group by 1
            )
            select count(*), count(*) filter (where b.value is distinct from e.n), sum(b.value), sum(e.n),
                   (select max(date_key) from r2.gold.build_pig_boreholes)
            from b full join e on b.code = e.code
            """,
        )[0]
        report["vs_build_pig_boreholes"] = dict(
            zip(["areas", "differ", "build_sum", "entity_sum", "build_date"], [str(x) for x in cmp], strict=True)
        )
    except duckdb.Error as exc:
        report["vs_build_pig_boreholes"] = "not in production: " + str(exc)[:200]
    report["spot"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select id_cbdg, depth_m, drilling_purpose, drilling_year, locality, gmina_key, powiat_key, "
            "voivodeship_key from ent order by depth_m desc nulls last limit 3",
        )
    ]
    report["spot_warsaw"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select count(*), max(depth_m), min(drilling_year) from ent where gmina_key = 'TERC:1465011'",
        )
    ]
    report["seconds"] = round(time.monotonic() - t0)

    if report["rows"] != report["silver_rows"]:
        problems.append("rows differ from Silver")
    if report["duplicate_id"] or report["distinct_id"] != report["rows"]:
        problems.append("duplicate id_cbdg")
    if any(report["nulls"].values()):
        problems.append("nulls in not_null columns")
    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the gugik_prg map")
    if report["key_shape_errors"]:
        problems.append("key shape errors")
    report["problems"] = problems

    (OUT / "pig_borehole_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "pig_borehole trial: summary",
        {
            k: report[k]
            for k in (
                "silver_from", "rows", "silver_rows", "distinct_id", "duplicate_id", "nulls", "key_shape_errors",
                "map_rows_prg", "map_rows_all", "map_duplicate_codes", "build_seconds", "seconds", "problems",
            )
        },
    )  # fmt: skip
    annotate(
        "notice",
        "pig_borehole trial: areas",
        {
            "levels": report["levels"],
            "gmina_border": report["gmina_border_points"],
            "outside": report["outside_every_gmina"],
            "unmatched": report["unmatched_codes"],
            "name_vs_key": report["name_vs_key_voivodeship"],
        },
    )
    annotate(
        "notice",
        "pig_borehole trial: build stage and versions",
        {"vs_build": report["vs_build_pig_boreholes"], "silver": report["silver_versions"], "dates": report["dates"]},
    )
    annotate(
        "notice",
        "pig_borehole trial: spot rows",
        {"deepest": report["spot"], "warsaw": report["spot_warsaw"], "purposes": report["purposes"]},
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
