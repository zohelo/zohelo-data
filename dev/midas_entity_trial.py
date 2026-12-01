"""Dev trial for the PIG-PIB MIDAS (PL-ENV-015, pig_midas) Gold entity tables (#3533).

Usage: python -m dev.midas_entity_trial

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of the three entity tables, poc_map_geography and their Silver refs
  map      the compiled poc_map_geography into a local DuckDB table
  build    each compiled entity table, its map reference pointed at the local table, against production Silver and PRG
  checks   rows = Silver per layer, unique key, nulls, keys per level, key shape, other keys tested, counts per
           voivodeship against production gold.build_pig_midas, authorities, spot rows

Output: $DEV_OUTPUT_DIR/midas_entity_trial.json and at most 6 annotations.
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
TABLES = {
    "pig_midas_deposit": ("pig_midas_deposits", "objectid"),
    "pig_midas_mining_area": ("pig_midas_mining_areas", "contour_id"),
    "pig_midas_mining_terrain": ("pig_midas_mining_terrains", "contour_id"),
}
MODELS = (*TABLES, "poc_map_geography", *(v[0] for v in TABLES.values()), "prg_units")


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


def s(rows):
    return [[str(x) for x in r] for r in rows]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    t0 = time.monotonic()
    models = compiled()
    con = connect()

    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    report["map_rows_prg"] = q(con, "select count(*) from map_geo where source_system = 'gugik_prg'")[0][0]
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'gugik_prg' "
        "group by 1 having count(*) > 1)",
    )[0][0]
    map_rel = models["poc_map_geography"]["relation"]

    for table, (silver, idcol) in TABLES.items():
        r: dict = {}
        silver_rel = models[silver]["relation"]
        sql = models[table]["sql"]
        for rel in (map_rel, silver_rel, models["prg_units"]["relation"]):
            if rel not in sql:
                raise RuntimeError(f"{rel} not found in the compiled SQL of {table}")
        t1 = time.monotonic()
        con.execute(f"create table {table} as " + sql.replace(map_rel, "map_geo"))
        r["build_seconds"] = round(time.monotonic() - t1)
        r["silver_by_layer"] = s(
            q(con, f"select layer, snapshot_date, count(*) from {silver_rel} group by all order by 1")
        )
        r["rows_by_layer"] = s(q(con, f"select layer, snapshot_date, count(*) from {table} group by all order by 1"))
        r["rows"] = q(con, f"select count(*) from {table}")[0][0]
        r["silver_rows"] = q(con, f"select count(*) from {silver_rel}")[0][0]
        r["duplicate_key"] = q(
            con, f"select count(*) from (select layer, {idcol} from {table} group by all having count(*) > 1)"
        )[0][0]
        r["duplicate_id_across_layers"] = q(
            con, f"select count(*) from (select {idcol} from {table} group by all having count(*) > 1)"
        )[0][0]
        cols = ["layer", idcol, "gmina_key", "powiat_key", "voivodeship_key", "point_lon", "point_lat", "snapshot_date"]
        if table == "pig_midas_deposit":
            cols.append("deposit_number")
        r["nulls"] = dict(
            zip(cols, q(con, "select " + ", ".join(f"count(*) filter (where {c} is null)" for c in cols)
                        + f" from {table}")[0], strict=True)
        )  # fmt: skip
        levels = {}
        for lvl in ("gmina", "powiat", "voivodeship"):
            levels[lvl] = dict(
                zip(
                    ["terc", "_Z", "_X"],
                    q(
                        con,
                        f"select count(*) filter (where {lvl}_key like 'TERC:%'), "
                        f"count(*) filter (where {lvl}_key = '_Z'), count(*) filter (where {lvl}_key = '_X') "
                        f"from {table}",
                    )[0],
                    strict=True,
                )
            )
        r["levels"] = levels
        r["key_shape_errors"] = q(
            con,
            f"select count(*) from {table} "
            "where (gmina_key like 'TERC:%' and gmina_key <> 'TERC:' || gmina_teryt_code) "
            "or (gmina_key like 'TERC:%' and powiat_key <> 'TERC:' || substr(gmina_teryt_code, 1, 4)) "
            "or (gmina_key like 'TERC:%' and voivodeship_key <> 'TERC:' || substr(gmina_teryt_code, 1, 2)) "
            "or (gmina_key = '_Z' and gmina_teryt_code is not null)",
        )[0][0]
        r["z_points"] = s(
            q(
                con,
                f"select layer, count(*), round(min(point_lat), 2), round(max(point_lat), 2) from {table} "
                "where voivodeship_key = '_Z' group by 1 order by 1",
            )
        )
        if table == "pig_midas_deposit":
            r["alt_key_duplicates"] = q(
                con,
                f"select count(*) from (select layer, deposit_number, deposit_field, mineral_code from {table} "
                "group by all having count(*) > 1)",
            )[0][0]
            r["deposit_numbers"] = s(
                q(con, f"select layer, count(distinct deposit_number) from {table} group by 1 order by 1")
            )
            cmp_sql = f"""
                with e as (
                    select voivodeship_key as k, count(distinct deposit_number) as n from {table}
                    where layer = 'deposits' group by 1
                    union all
                    select 'PL', count(distinct deposit_number) from {table} where layer = 'deposits'
                ),
                b as (
                    select geography_key as k, value from r2.gold.build_pig_midas
                    where measure_key = 'pig_midas:deposits:deposits:documented' and is_total
                )
                select coalesce(e.k, b.k), e.n, b.value from e full join b on e.k = b.k
                where e.n is distinct from b.value order by 1
            """
            r["spot"] = s(
                q(
                    con,
                    f"select layer, objectid, deposit_number, deposit_name, deposit_field, mineral, gmina_key, "
                    f"voivodeship_key from {table} where deposit_name ilike 'Bełchatów%' order by objectid limit 4",
                )
            )
        else:
            cmp_sql = f"""
                with e as (
                    select voivodeship_key as k, count(*) as n from {table}
                    where layer = 'mining_areas' and status = 'aktualny' group by 1
                    union all
                    select 'PL', count(*) from {table} where layer = 'mining_areas' and status = 'aktualny'
                ),
                b as (
                    select geography_key as k, value from r2.gold.build_pig_midas
                    where measure_key = 'pig_midas:mining_areas:mining_areas:current' and is_total
                )
                select coalesce(e.k, b.k), e.n, b.value from e full join b on e.k = b.k
                where e.n is distinct from b.value order by 1
            """
            r["authorities_top"] = s(
                q(
                    con,
                    f"select designating_authority, count(*) from {table} group by 1 order by 2 desc limit 12",
                )
            )
            r["abolishing_authorities_top"] = s(
                q(
                    con,
                    f"select abolishing_authority, count(*) from {table} group by 1 order by 2 desc limit 6",
                )
            )
            r["spot"] = s(
                q(
                    con,
                    f"select layer, contour_id, name, status, register_number, legal_area_m2, gmina_key, "
                    f"voivodeship_key from {table} where name ilike '%Bełchatów%' order by contour_id limit 4",
                )
            )
        if table == "pig_midas_mining_terrain":
            r["vs_build"] = "no build-stage measure for mining terrains"
        else:
            try:
                r["vs_build"] = {"differences": s(q(con, cmp_sql))}
            except duckdb.Error as exc:
                r["vs_build"] = "not comparable: " + str(exc)[:200]
        report[table] = r

        if r["rows"] != r["silver_rows"]:
            problems.append(f"{table}: rows differ from Silver")
        if r["duplicate_key"]:
            problems.append(f"{table}: duplicate key")
        if any(r["nulls"].values()):
            problems.append(f"{table}: nulls in not_null columns")
        if r["key_shape_errors"]:
            problems.append(f"{table}: key shape errors")
        if r["levels"]["gmina"]["_X"] or r["levels"]["voivodeship"]["_X"]:
            problems.append(f"{table}: unmapped codes")

    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the gugik_prg map")
    report["seconds"] = round(time.monotonic() - t0)
    report["problems"] = problems

    (OUT / "midas_entity_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "midas entity trial: summary",
        {
            "problems": problems,
            "map_rows_prg": report["map_rows_prg"],
            "seconds": report["seconds"],
            **{
                t: {k: report[t][k] for k in ("rows", "silver_rows", "duplicate_key", "nulls", "key_shape_errors")}
                for t in TABLES
            },
        },
    )
    for t in TABLES:
        annotate(
            "notice",
            f"midas entity trial: {t}",
            {k: v for k, v in report[t].items() if k not in ("nulls", "authorities_top", "abolishing_authorities_top")},
        )
    annotate(
        "notice",
        "midas entity trial: authorities",
        {
            t: {"designating": report[t]["authorities_top"], "abolishing": report[t]["abolishing_authorities_top"]}
            for t in ("pig_midas_mining_area", "pig_midas_mining_terrain")
        },
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
