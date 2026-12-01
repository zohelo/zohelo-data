"""Dev trial for the GUGiK PRNG (PL-ENV-002, gugik_prng) Gold entity table prng_object (#3531).

Usage: python -m dev.prng_object_trial

Read only: nothing is written to R2 (no scratch namespace is needed). Steps:
  compile  `dbt compile --target prod` of prng_object, poc_map_geography, prng_objects, prng_object_gminas
  map      the compiled poc_map_geography into a local DuckDB table
  silver   production silver.prng_objects and silver.prng_object_gminas; if missing, main's models built locally
  build    the compiled prng_object, its map (and if needed Silver) references pointed at the local tables
  checks   rows against Silver per entity, duplicate and null prng_id, nulls in the yml's not_null columns, keys per
           level, key shape, objects per gmina_count, totals against production gold.build_gugik_prng, spot rows

Output: $DEV_OUTPUT_DIR/prng_object_trial.json and at most 5 annotations.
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
MODELS = ("prng_object", "poc_map_geography", "prng_objects", "prng_object_gminas")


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

    objects_rel = models["prng_objects"]["relation"]
    gminas_rel = models["prng_object_gminas"]["relation"]
    try:
        q(con, f"select count(*) from {objects_rel}")
        q(con, f"select count(*) from {gminas_rel}")
        report["silver_from"] = "production"
        objects, gminas = objects_rel, gminas_rel
    except duckdb.Error as exc:
        report["silver_from"] = "built from production Bronze (" + str(exc)[:120] + ")"
        con.execute("create table objects_local as " + models["prng_objects"]["sql"])
        con.execute(
            "create table gminas_local as " + models["prng_object_gminas"]["sql"].replace(objects_rel, "objects_local")
        )
        objects, gminas = "objects_local", "gminas_local"
    report["silver_rows"] = q(con, f"select count(*) from {objects}")[0][0]
    report["silver_by_entity"] = [
        [str(x) for x in r]
        for r in q(con, f"select entity, export_date, source_version, count(*) from {objects} group by all order by 1")
    ]
    report["silver_gmina_rows"] = q(con, f"select count(*) from {gminas}")[0][0]

    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    report["map_rows_prng"] = q(con, "select count(*) from map_geo where source_system = 'gugik_prng'")[0][0]
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'gugik_prng' "
        "group by 1 having count(*) > 1)",
    )[0][0]

    sql = models["prng_object"]["sql"]
    relation = models["poc_map_geography"]["relation"]
    for rel in (relation, objects_rel, gminas_rel):
        if rel not in sql:
            raise RuntimeError(f"{rel} not found in the compiled SQL")
    sql = sql.replace(relation, "map_geo")
    if objects != objects_rel:
        sql = sql.replace(gminas_rel, gminas).replace(objects_rel, objects)
    t1 = time.monotonic()
    con.execute("create table ent as " + sql)
    report["build_seconds"] = round(time.monotonic() - t1)

    report["rows"] = q(con, "select count(*) from ent")[0][0]
    report["rows_by_entity"] = [list(r) for r in q(con, "select entity, count(*) from ent group by 1 order by 1")]
    report["distinct_id"] = q(con, "select count(distinct prng_id) from ent")[0][0]
    report["duplicate_id"] = q(con, "select count(*) from (select prng_id from ent group by 1 having count(*) > 1)")[0][
        0
    ]
    cols = ["prng_id", "entity", "name", "gmina_count", "gmina_key", "powiat_key", "voivodeship_key", "export_date"]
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
        "select count(*) from ent where gmina_key like 'TERC:%' and (gmina_key <> 'TERC:' || gmina_code "
        "or (powiat_key like 'TERC:%' and powiat_key <> 'TERC:' || substr(gmina_code, 1, 4)) "
        "or (voivodeship_key like 'TERC:%' and voivodeship_key <> 'TERC:' || substr(gmina_code, 1, 2)))",
    )[0][0]
    report["by_gmina_count"] = [
        list(r)
        for r in q(
            con,
            "select gmina_count, count(*), count(*) filter (where gmina_key like 'TERC:%'), "
            "count(*) filter (where powiat_key like 'TERC:%'), count(*) filter (where voivodeship_key like 'TERC:%') "
            "from ent group by 1 order by 1",
        )
    ]
    # gmina_count = 1 must give a gmina key; 0 must give none; >1 none
    report["gmina_count_rule_errors"] = q(
        con,
        "select count(*) from ent where (gmina_count = 1 and gmina_key = '_Z') or (gmina_count <> 1 and gmina_key <> '_Z')",
    )[0][0]
    report["unmatched_codes"] = [
        list(r)
        for r in q(
            con,
            "select coalesce(gmina_code, 'powiat/woj'), count(*) from ent where gmina_key = '_X' or powiat_key = '_X' "
            "or voivodeship_key = '_X' group by 1 order by 2 desc limit 10",
        )
    ]
    report["kinds_top"] = [
        list(r) for r in q(con, "select entity, object_kind, count(*) from ent group by all order by 3 desc limit 8")
    ]
    try:
        cmp = q(
            con,
            """
            with b as (
                select block_id as entity, value, date_key from r2.gold.build_gugik_prng
                where is_total and geography_source_code = 'PL'
            ),
            e as (select entity, count(*) as n, max(export_date) as d from ent group by 1)
            select e.entity, b.value, e.n, b.date_key, e.d from e left join b using (entity) order by 1
            """,
        )
        report["vs_build_gugik_prng_pl"] = [[str(x) for x in r] for r in cmp]
    except duckdb.Error as exc:
        report["vs_build_gugik_prng_pl"] = "not in production: " + str(exc)[:200]
    report["spot_warsaw"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select prng_id, name, object_kind, simc_id, gmina_key, powiat_key, voivodeship_key, latitude, longitude "
            "from ent where entity = 'miejscowosci' and name = 'Warszawa' and object_kind = 'miasto'",
        )
    ]
    report["spot_vistula"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select prng_id, name, object_kind, representation_kind, gmina_codes, gmina_count, gmina_key, "
            "voivodeship_key from ent where name = 'Wisła' and object_category = 'hydrografia' limit 3",
        )
    ]
    report["seconds"] = round(time.monotonic() - t0)

    if report["rows"] != report["silver_rows"]:
        problems.append("rows differ from Silver")
    if report["duplicate_id"] or report["distinct_id"] != report["rows"]:
        problems.append("duplicate prng_id")
    if any(report["nulls"].values()):
        problems.append("nulls in not_null columns")
    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the gugik_prng map")
    if report["key_shape_errors"]:
        problems.append("key shape errors")
    if report["gmina_count_rule_errors"]:
        problems.append("gmina_count rule errors")
    report["problems"] = problems

    (OUT / "prng_object_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "prng_object trial: summary",
        {
            k: report[k]
            for k in (
                "silver_from", "rows", "silver_rows", "rows_by_entity", "distinct_id", "duplicate_id", "nulls",
                "key_shape_errors", "gmina_count_rule_errors", "map_rows_prng", "map_duplicate_codes",
                "build_seconds", "seconds", "problems",
            )
        },
    )  # fmt: skip
    annotate(
        "notice",
        "prng_object trial: areas",
        {
            "levels": report["levels"],
            "by_gmina_count": report["by_gmina_count"],
            "unmatched": report["unmatched_codes"],
        },
    )
    annotate(
        "notice",
        "prng_object trial: build stage and versions",
        {
            "vs_build_pl": report["vs_build_gugik_prng_pl"],
            "silver": report["silver_by_entity"],
            "silver_gmina_rows": report["silver_gmina_rows"],
        },
    )
    annotate(
        "notice",
        "prng_object trial: spot rows",
        {"warsaw": report["spot_warsaw"], "vistula": report["spot_vistula"], "kinds": report["kinds_top"]},
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
