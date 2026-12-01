"""Dev trial for the GUS TERYT (PLS-007, gus_teryt) Gold entity table teryt_locality (#1192).

Usage: python -m dev.teryt_locality_trial

Read only: nothing is written to R2 (no scratch namespace is needed). Steps:
  compile  `dbt compile --target prod --select teryt_locality poc_map_geography` (reads catalog metadata only)
  map      the compiled poc_map_geography into a local DuckDB table
  build    the compiled teryt_locality, its gold.map_geography reference pointed at that local table, into a
           local DuckDB table; production Silver is read through the attached R2 catalog
  checks   rows against silver.teryt_simc, duplicate and null simc_code, nulls in the yml's not_null columns,
           '_X' per area level, SYMPOD references, counts per gmina against production gold.build_gus_teryt,
           spot rows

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
            "--select", "teryt_locality", "poc_map_geography",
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
        if node.get("resource_type") == "model" and node["name"] in ("teryt_locality", "poc_map_geography"):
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

    report["silver_rows"] = q(con, "select count(*) from r2.silver.teryt_simc")[0][0]
    report["silver_versions"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select catalogue_date, min(state_date), max(state_date), count(distinct raw_sha256), count(*) "
            "from r2.silver.teryt_simc group by 1 order by 1",
        )
    ]
    con.execute("create table map_geo as " + models["poc_map_geography"]["sql"])
    report["map_rows_teryt"] = q(con, "select count(*) from map_geo where source_system = 'gus_teryt'")[0][0]
    report["map_duplicate_codes"] = q(
        con,
        "select count(*) from (select source_code from map_geo where source_system = 'gus_teryt' "
        "group by 1 having count(*) > 1)",
    )[0][0]
    sql = models["teryt_locality"]["sql"]
    relation = models["poc_map_geography"]["relation"]
    if relation not in sql:
        raise RuntimeError(f"map relation {relation} not found in the compiled SQL")
    t1 = time.monotonic()
    con.execute("create table ent as " + sql.replace(relation, "map_geo"))
    report["build_seconds"] = round(time.monotonic() - t1)

    report["rows"] = q(con, "select count(*) from ent")[0][0]
    report["distinct_simc"] = q(con, "select count(distinct simc_code) from ent")[0][0]
    report["duplicate_simc"] = q(
        con, "select count(*) from (select simc_code from ent group by 1 having count(*) > 1)"
    )[0][0]
    nulls = q(
        con,
        "select count(*) filter (where simc_code is null), count(*) filter (where name_pl is null), "
        "count(*) filter (where gmina_key is null), count(*) filter (where powiat_key is null), "
        "count(*) filter (where voivodeship_key is null), count(*) filter (where locality_type_code is null), "
        "count(*) filter (where state_date is null) from ent",
    )[0]
    report["nulls"] = dict(
        zip(["simc_code", "name_pl", "gmina_key", "powiat_key", "voivodeship_key", "locality_type_code",
             "state_date"], nulls, strict=True)
    )  # fmt: skip
    report["unmatched"] = dict(
        zip(
            ["gmina", "powiat", "voivodeship"],
            q(
                con,
                "select count(*) filter (where gmina_key = '_X'), count(*) filter (where powiat_key = '_X'), "
                "count(*) filter (where voivodeship_key = '_X') from ent",
            )[0],
            strict=True,
        )
    )
    report["unmatched_codes"] = [
        list(r)
        for r in q(
            con,
            "select gmina_terc_code, count(*) from ent where '_X' in (gmina_key, powiat_key, voivodeship_key) "
            "group by 1 order by 2 desc limit 10",
        )
    ]
    report["key_shape_errors"] = q(
        con,
        "select count(*) from ent where gmina_key <> 'TERC:' || gmina_terc_code "
        "or powiat_key <> 'TERC:' || substr(gmina_terc_code, 1, 4) "
        "or voivodeship_key <> 'TERC:' || substr(gmina_terc_code, 1, 2)",
    )[0][0]
    report["parents"] = dict(
        zip(
            ["with_parent", "parent_missing", "independent_name"],
            q(
                con,
                "select count(parent_simc_code), count(*) filter (where parent_simc_code is not null and "
                "parent_simc_code not in (select simc_code from ent)), count(*) filter (where is_independent_name) "
                "from ent",
            )[0],
            strict=True,
        )
    )
    report["types"] = [
        list(r) for r in q(con, "select locality_type_code, count(*) from ent group by 1 order by 2 desc limit 12")
    ]
    report["dates"] = [
        [str(x) for x in r]
        for r in q(con, "select catalogue_date, source_version, count(*) from ent group by all order by 1")
    ]
    # the same records as the build stage counts: SIMC '_T' per gmina in production gold.build_gus_teryt
    try:
        cmp = q(
            con,
            """
            with b as (
                select geography_source_code as code, value from r2.gold.build_gus_teryt
                where block_id = 'simc' and is_total and length(geography_source_code) = 7
            ),
            e as (select gmina_terc_code as code, count(*) as n from ent group by 1)
            select count(*), count(*) filter (where b.value is distinct from e.n), sum(b.value), sum(e.n)
            from b full join e on b.code = e.code
            """,
        )[0]
        report["vs_build_gus_teryt_gminas"] = dict(
            zip(["gminas", "differ", "build_sum", "entity_sum"], cmp, strict=True)
        )
    except duckdb.Error as exc:
        report["vs_build_gus_teryt_gminas"] = "not in production: " + str(exc)[:200]
    report["spot"] = [
        [str(x) for x in r]
        for r in q(
            con,
            "select simc_code, name_pl, locality_type_code, parent_simc_code, gmina_key, powiat_key, "
            "voivodeship_key, state_date from ent where simc_code in ('0918123', '0950463', '0986283', '0965169') "
            "or (name_pl = 'Kraków' and locality_type_code = '96') order by simc_code",
        )
    ]
    report["warsaw_parts"] = q(con, "select count(*) from ent where parent_simc_code = '0918123'")[0][0]
    report["seconds"] = round(time.monotonic() - t0)

    if report["rows"] != report["silver_rows"]:
        problems.append("rows differ from silver.teryt_simc")
    if report["duplicate_simc"] or report["distinct_simc"] != report["rows"]:
        problems.append("duplicate simc_code")
    if any(report["nulls"][k] for k in ("simc_code", "name_pl", "gmina_key", "powiat_key", "voivodeship_key")):
        problems.append("nulls in not_null columns")
    if report["map_duplicate_codes"]:
        problems.append("duplicate codes in the gus_teryt map")
    report["problems"] = problems

    (OUT / "teryt_locality_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    level = "error" if problems else "notice"
    annotate(
        level,
        "teryt_locality trial: summary",
        {
            k: report[k]
            for k in (
                "rows", "silver_rows", "distinct_simc", "duplicate_simc", "nulls", "unmatched", "key_shape_errors",
                "map_rows_teryt", "map_duplicate_codes", "dates", "seconds", "problems",
            )
        },
    )  # fmt: skip
    annotate(
        "notice",
        "teryt_locality trial: silver versions and parents",
        {"silver": report["silver_versions"], "parents": report["parents"], "unmatched": report["unmatched_codes"]},
    )
    annotate(
        "notice",
        "teryt_locality trial: types and build_gus_teryt",
        {"types": report["types"], "vs_build": report["vs_build_gus_teryt_gminas"]},
    )
    annotate(
        "notice", "teryt_locality trial: spot rows", {"rows": report["spot"], "warsaw_parts": report["warsaw_parts"]}
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
