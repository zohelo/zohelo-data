"""Dev trial for the Centrum e-Zdrowia registers (PLS-041/042/043, cez_registers) Gold entity tables.

Usage: python -m dev.cez_registers_entity_trial

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of the three entity tables, poc_map_geography, the Silver models and the
           build stage
  silver   production Silver when it exists; else the compiled Silver models against production Bronze, locally
  build    each compiled entity table against that Silver and the locally built map
  checks   rows = Silver, unique key, not_null columns, geography levels (TERC/_Z/_X, unmatched codes listed), active
           counts per voivodeship / powiat / Poland against the build stage (production gold.build_cez_registers, or
           the compiled build stage on the same Silver), spot rows

Output: $DEV_OUTPUT_DIR/cez_registers_entity_trial.json and at most 5 annotations.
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
    "cez_pharmacy": (
        "cez_pharmacies",
        "pharmacy_id",
        ["pharmacy_id", "state_date", "status", "pharmacy_type", "voivodeship_key", "powiat_source_code",
         "powiat_key", "raw_sha256"],
    ),
    "cez_medicinal_product": (
        "cez_medicinal_products",
        "product_id",
        ["product_id", "state_date", "product_type", "procedure_type", "atc_codes", "raw_sha256"],
    ),
    "cez_wholesaler": (
        "cez_wholesalers",
        "wholesaler_id",
        ["wholesaler_id", "state_date", "status", "wholesaler_type", "voivodeship_key", "powiat_key", "raw_sha256"],
    ),
}
BUILD_MODEL = "poc_build_cez_registers"
MODELS = (*TABLES, "poc_map_geography", BUILD_MODEL, *(v[0] for v in TABLES.values()))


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


def exists(con, rel: str) -> bool:
    try:
        con.execute(f"select 1 from {rel} limit 0")
        return True
    except duckdb.Error:
        return False


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    problems: list[str] = []
    t0 = time.monotonic()
    models = compiled()
    con = connect()

    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    map_rel = models["poc_map_geography"]["relation"]
    report["map_rows"] = q(con, "select count(*) from map_geo where source_system = 'cez_registers'")[0][0]
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'cez_registers' "
        "group by 1 having count(*) > 1)",
    )[0][0]

    # Silver: production when it exists, else built locally from production Bronze by the compiled Silver models
    replace: dict[str, str] = {map_rel: "map_geo"}
    report["silver_from"] = {}
    for _table, (silver, _key, _nn) in TABLES.items():
        rel = models[silver]["relation"]
        if exists(con, rel):
            report["silver_from"][silver] = "production"
        else:
            con.execute(f"create table local_{silver} as " + models[silver]["sql"])
            replace[rel] = f"local_{silver}"
            report["silver_from"][silver] = "built from production Bronze"

    def sub(sql: str) -> str:
        for a, b in replace.items():
            sql = sql.replace(a, b)
        return sql

    for table, (silver, key, notnull) in TABLES.items():
        r: dict = {}
        silver_rel = models[silver]["relation"]
        sql = models[table]["sql"]
        if silver_rel not in sql:
            raise RuntimeError(f"{silver_rel} not found in the compiled SQL of {table}")
        con.execute(f"create table {table} as " + sub(sql))
        src = replace.get(silver_rel, silver_rel)
        r["rows"] = q(con, f"select count(*) from {table}")[0][0]
        r["silver_rows"] = q(con, f"select count(*) from {src}")[0][0]
        r["state_dates"] = s(q(con, f"select state_date, count(*) from {table} group by 1 order by 1"))
        r["duplicate_key"] = q(con, f"select count(*) from (select {key} from {table} group by 1 having count(*) > 1)")[
            0
        ][0]
        r["nulls"] = dict(
            zip(
                notnull,
                q(con, "select " + ", ".join(f"count(*) filter (where {c} is null)" for c in notnull) + f" from {table}")[
                    0
                ],
                strict=True,
            )
        )
        r["columns"] = len(q(con, f"describe {table}"))
        r["silver_columns"] = len(q(con, f"describe select * from {src}"))
        report[table] = r
        if r["rows"] != r["silver_rows"]:
            problems.append(f"{table}: rows differ from Silver")
        if r["duplicate_key"]:
            problems.append(f"{table}: duplicate key")
        if any(r["nulls"].values()):
            problems.append(f"{table}: nulls in not_null columns")

    # build stage: production when it exists, else compiled on the same Silver
    build_rel = models[BUILD_MODEL]["relation"]
    if exists(con, build_rel):
        report["build_from"] = "production"
        build = build_rel
    else:
        con.execute("create table local_build as " + sub(models[BUILD_MODEL]["sql"]))
        report["build_from"] = "compiled on the trial's Silver"
        build = "local_build"

    def levels(t: str, col: str) -> dict:
        return dict(
            zip(
                ["terc", "_Z", "_X"],
                q(
                    con,
                    f"select count(*) filter (where {col} like 'TERC:%'), count(*) filter (where {col} = '_Z'), "
                    f"count(*) filter (where {col} = '_X') from {t}",
                )[0],
                strict=True,
            )
        )

    def vs_build(t: str, col: str, measure: str, level_filter: str) -> list:
        return s(
            q(
                con,
                f"""
                with e as (
                    select {col} as k, count(*) as n from {t} where is_active group by 1
                    union all select 'PL', count(*) from {t} where is_active
                ),
                p as (
                    select geography_key as k, value from {build}
                    where measure_key = '{measure}' and is_total and ({level_filter})
                )
                select coalesce(e.k, p.k), e.n, p.value from e full join p on e.k = p.k
                where e.n is distinct from p.value order by 1
                """,
            )
        )

    ph = report["cez_pharmacy"]
    ph["by_status"] = s(q(con, "select status, count(*) from cez_pharmacy group by 1 order by 2 desc"))
    ph["voivodeship_levels"] = levels("cez_pharmacy", "voivodeship_key")
    ph["powiat_levels"] = levels("cez_pharmacy", "powiat_key")
    ph["powiat_unmatched"] = s(
        q(
            con,
            "select powiat_source_code, powiat_name, status, count(*) from cez_pharmacy where powiat_key = '_X' "
            "group by all order by 4 desc limit 25",
        )
    )
    ph["powiat_unmatched_active"] = q(con, "select count(*) from cez_pharmacy where powiat_key = '_X' and is_active")[
        0
    ][0]
    m = "cez_registers:pharmacies:facilities:active_pharmacies"
    ph["vs_build_voivodeship"] = vs_build("cez_pharmacy", "voivodeship_key", m, "length(geography_key) = 7 or geography_key = 'PL'")
    ph["vs_build_powiat"] = vs_build(
        "cez_pharmacy", "powiat_key", m, "length(geography_key) = 9 or geography_key in ('PL', '_X')"
    )
    ph["spot"] = s(
        q(
            con,
            "select pharmacy_type, count(*) from cez_pharmacy where is_active group by 1 order by 2 desc limit 4",
        )
    )
    ph["warsaw_active"] = s(
        q(con, "select powiat_key, count(*) from cez_pharmacy where is_active and powiat_key = 'TERC:1465' group by 1")
    )
    ph["terc_filled"] = q(con, "select count(*) filter (where terc is not null) from cez_pharmacy")[0][0]
    if ph["voivodeship_levels"]["_X"]:
        problems.append("cez_pharmacy: unmapped voivodeship codes")
    if ph["vs_build_voivodeship"] or ph["vs_build_powiat"]:
        problems.append("cez_pharmacy: active counts differ from the build stage")

    wh = report["cez_wholesaler"]
    wh["by_status"] = s(q(con, "select status, wholesaler_type, count(*) from cez_wholesaler group by all order by 3 desc"))
    wh["voivodeship_levels"] = levels("cez_wholesaler", "voivodeship_key")
    wh["powiat_levels"] = levels("cez_wholesaler", "powiat_key")
    wh["powiat_unmatched"] = s(
        q(
            con,
            "select powiat_source_code, powiat_name, count(*) from cez_wholesaler where powiat_key = '_X' "
            "group by all order by 3 desc limit 15",
        )
    )
    wh["vs_build_voivodeship"] = vs_build(
        "cez_wholesaler",
        "voivodeship_key",
        "cez_registers:wholesalers:facilities:active_wholesalers",
        "length(geography_key) = 7 or geography_key = 'PL'",
    )
    if wh["voivodeship_levels"]["_X"]:
        problems.append("cez_wholesaler: unmapped voivodeship codes")
    if wh["vs_build_voivodeship"]:
        problems.append("cez_wholesaler: active counts differ from the build stage")

    mp = report["cez_medicinal_product"]
    mp["by_type"] = s(q(con, "select product_type, count(*) from cez_medicinal_product group by 1 order by 1"))
    mp["vs_build"] = s(
        q(
            con,
            f"select value from {build} where measure_key = "
            "'cez_registers:medicinal_products:medicinal_products:listed' and is_total and geography_key = 'PL'",
        )
    )
    mp["no_atc"] = q(con, "select count(*) from cez_medicinal_product where len(atc_codes) = 0")[0][0]
    mp["spot"] = s(
        q(
            con,
            "select product_id, product_name, product_type, procedure_type, atc_codes from cez_medicinal_product "
            "where product_name ilike 'Apap%' order by product_id limit 3",
        )
    )
    if [[str(mp["rows"])]] != [[v[0].split(".")[0]] for v in mp["vs_build"]]:
        problems.append("cez_medicinal_product: rows differ from the build stage's Poland count")

    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the cez_registers map")
    report["seconds"] = round(time.monotonic() - t0)
    report["problems"] = problems

    (OUT / "cez_registers_entity_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "cez registers entity trial: summary",
        {
            "problems": problems,
            "seconds": report["seconds"],
            "silver_from": report["silver_from"],
            "build_from": report["build_from"],
            **{k: {x: report[k][x] for x in ("rows", "silver_rows", "duplicate_key", "nulls", "state_dates")} for k in TABLES},
        },
    )
    annotate("notice", "cez registers entity trial: pharmacies", {k: v for k, v in ph.items() if k != "nulls"})
    annotate("notice", "cez registers entity trial: wholesalers", {k: v for k, v in wh.items() if k != "nulls"})
    annotate("notice", "cez registers entity trial: medicinal products", {k: v for k, v in mp.items() if k != "nulls"})
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
