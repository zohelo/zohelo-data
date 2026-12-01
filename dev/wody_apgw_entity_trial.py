"""Dev trial for the Wody Polskie aPGW (PL-ENV-013, wody_polskie_apgw) Gold entity tables (#3535).

Usage: python -m dev.wody_apgw_entity_trial

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of the three entity tables, poc_map_geography and their Silver refs
  map      the compiled poc_map_geography into a local DuckDB table
  build    each compiled entity table, its map reference pointed at the local table, against production Silver
  checks   rows = Silver, unique key, not_null columns, accepted values, voivodeship keys (TERC/_Z/_X, shape),
           counts per voivodeship and for Poland against production gold.build_wody_polskie_apgw, spot rows,
           samples of the published powiat and gmina lists

Output: $DEV_OUTPUT_DIR/wody_apgw_entity_trial.json and at most 5 annotations.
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
    "wody_polskie_apgw_surface_water_body": (
        "wody_polskie_apgw_surface_water_bodies",
        ["plan_cycle", "jcwp_code"],
        ["plan_cycle", "jcwp_code", "category", "voivodeship_count", "voivodeship_key", "edition_date", "raw_sha256"],
    ),
    "wody_polskie_apgw_groundwater_body": (
        "wody_polskie_apgw_groundwater_bodies",
        ["plan_cycle", "jcwpd_code"],
        ["plan_cycle", "jcwpd_code", "edition_date", "raw_sha256"],
    ),
    "wody_polskie_apgw_planning_unit": (
        "wody_polskie_apgw_planning_units",
        ["plan_cycle", "unit_kind", "unit_code"],
        ["plan_cycle", "unit_kind", "unit_code", "edition_date", "raw_sha256"],
    ),
}
MODELS = (*TABLES, "poc_map_geography", *(v[0] for v in TABLES.values()))
BUILD = "r2.gold.build_wody_polskie_apgw"
SURFACE = "wody_polskie_apgw_surface_water_body"


def annotate(level: str, title: str, data) -> None:
    from ingestion.common.report import annotate as report

    report(level, title, data)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute("SET memory_limit = '8GB'")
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
    map_rel = models["poc_map_geography"]["relation"]
    report["map_rows"] = s(
        q(con, "select source_code, geography_key from map_geo where source_system = 'wody_polskie_apgw' order by 1")
    )
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'wody_polskie_apgw' "
        "group by 1 having count(*) > 1)",
    )[0][0]

    for table, (silver, key, notnull) in TABLES.items():
        r: dict = {}
        silver_rel = models[silver]["relation"]
        sql = models[table]["sql"]
        if silver_rel not in sql:
            raise RuntimeError(f"{silver_rel} not found in the compiled SQL of {table}")
        con.execute(f"create table {table} as " + sql.replace(map_rel, "map_geo"))
        r["rows"] = q(con, f"select count(*) from {table}")[0][0]
        r["silver_rows"] = q(con, f"select count(*) from {silver_rel}")[0][0]
        r["by_cycle"] = s(q(con, f"select plan_cycle, edition_date, count(*) from {table} group by all order by 1"))
        r["duplicate_key"] = q(
            con, f"select count(*) from (select {', '.join(key)} from {table} group by all having count(*) > 1)"
        )[0][0]
        r["nulls"] = dict(
            zip(
                notnull,
                q(
                    con,
                    "select " + ", ".join(f"count(*) filter (where {c} is null)" for c in notnull) + f" from {table}",
                )[0],
                strict=True,
            )
        )
        r["columns"] = len(q(con, f"describe {table}"))
        r["silver_columns"] = len(q(con, f"describe select * from {silver_rel}"))
        report[table] = r
        if r["rows"] != r["silver_rows"]:
            problems.append(f"{table}: rows differ from Silver")
        if r["duplicate_key"]:
            problems.append(f"{table}: duplicate key")
        if any(r["nulls"].values()):
            problems.append(f"{table}: nulls in not_null columns")

    t = SURFACE
    r = report[t]
    r["by_category"] = s(q(con, f"select category, is_reservoir, count(*) from {t} group by all order by 1, 2"))
    r["voivodeship_count"] = s(q(con, f"select voivodeship_count, count(*) from {t} group by 1 order by 1"))
    r["voivodeship_levels"] = dict(
        zip(
            ["terc", "_Z", "_X"],
            q(
                con,
                f"select count(*) filter (where voivodeship_key like 'TERC:%'), "
                f"count(*) filter (where voivodeship_key = '_Z'), count(*) filter (where voivodeship_key = '_X') "
                f"from {t}",
            )[0],
            strict=True,
        )
    )
    r["key_shape_errors"] = q(
        con,
        f"select count(*) from {t} where (voivodeship_count = 1 and voivodeship_key <> 'TERC:' || voivodeship_codes) "
        "or (voivodeship_count <> 1 and voivodeship_key <> '_Z')",
    )[0][0]
    r["count_vs_parts"] = q(
        con,
        f"select count(*) from {t} where voivodeship_count <> voivodeship_parts",
    )[0][0]
    # every body named in a voivodeship's list, against the build stage's surface.all per voivodeship and Poland
    r["vs_build"] = s(
        q(
            con,
            f"""
            with e as (
                select g.geography_key as k, count(*) as n
                from {t} as b cross join unnest(string_split(b.voivodeship_codes, ',')) as v (code)
                left join map_geo as g on g.source_system = 'wody_polskie_apgw' and g.source_code = v.code
                group by 1
                union all
                select 'PL', count(*) from {t}
            ),
            p as (
                select geography_key as k, value from {BUILD}
                where measure_key = 'wody_polskie_apgw:water_bodies:water_bodies:surface.all' and is_total
            )
            select coalesce(e.k, p.k), e.n, p.value from e full join p on e.k = p.k
            where e.n is distinct from p.value order by 1
            """,
        )
    )
    r["single_voivodeship_by_key"] = s(
        q(con, f"select voivodeship_key, count(*) from {t} group by 1 order by 2 desc limit 18")
    )
    r["spot"] = s(
        q(
            con,
            f"select jcwp_code, jcwp_name, category, area_km2, river_basin_district_code, voivodeships, "
            f"voivodeship_key, overall_status from {t} "
            "where jcwp_name ilike '%niardwy%' or jcwp_name ilike 'Wisła od%' "
            "order by jcwp_code limit 5",
        )
    )
    r["published_lists_sample"] = s(
        q(con, f"select jcwp_code, powiats, gminas from {t} where voivodeship_count = 2 order by jcwp_code limit 2")
    )
    r["lake_area_km2"] = q(con, f"select round(sum(area_km2), 2) from {t} where category = 'lake'")[0][0]
    if r["key_shape_errors"]:
        problems.append(f"{t}: key shape errors")
    if r["voivodeship_levels"]["_X"]:
        problems.append(f"{t}: unmapped voivodeship codes")
    if r["vs_build"]:
        problems.append(f"{t}: counts differ from build_wody_polskie_apgw")

    g = report["wody_polskie_apgw_groundwater_body"]
    g["area_km2"] = q(con, "select round(sum(area_km2), 2) from wody_polskie_apgw_groundwater_body")[0][0]
    g["vs_build"] = s(
        q(
            con,
            f"select value from {BUILD} where measure_key = 'wody_polskie_apgw:water_bodies:water_bodies:groundwater' "
            "and is_total and geography_key = 'PL'",
        )
    )
    if [[str(g["rows"])]] != [[v[0].split(".")[0]] for v in g["vs_build"]]:
        problems.append("groundwater: rows differ from the build stage's Poland count")
    p = report["wody_polskie_apgw_planning_unit"]
    p["by_kind"] = s(q(con, "select unit_kind, count(*) from wody_polskie_apgw_planning_unit group by 1 order by 1"))
    p["districts"] = s(
        q(
            con,
            "select unit_code, name_pl, area_km2 from wody_polskie_apgw_planning_unit "
            "where unit_kind = 'river_basin_district' order by unit_code",
        )
    )

    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the wody_polskie_apgw map")
    report["seconds"] = round(time.monotonic() - t0)
    report["problems"] = problems

    (OUT / "wody_apgw_entity_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "wody apgw entity trial: summary",
        {
            "problems": problems,
            "seconds": report["seconds"],
            **{k: {x: report[k][x] for x in ("rows", "silver_rows", "duplicate_key", "nulls")} for k in TABLES},
        },
    )
    annotate(
        "notice",
        "wody apgw entity trial: surface water bodies",
        {k: v for k, v in r.items() if k not in ("nulls", "published_lists_sample", "spot")},
    )
    annotate(
        "notice",
        "wody apgw entity trial: spot and published lists",
        {"spot": r["spot"], "lists": r["published_lists_sample"]},
    )
    annotate("notice", "wody apgw entity trial: groundwater and planning units", {"groundwater": g, "planning": p})
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
