"""Dev trial for the NFZ contracts (PLS-014, nfz_contracts) Gold entity tables.

Usage: python -m dev.nfz_contracts_entity_trial

Read only: nothing is written to R2. Steps:
  compile  `dbt compile --target prod` of the two entity tables, poc_map_geography, the Silver models and the build stage
  silver   production Silver when it exists; else the compiled Silver models against production Bronze, locally
  build    each compiled entity table against that Silver and the locally built map
  checks   rows = Silver, unique key, not_null columns, voivodeship keys (TERC/_X), amounts equal Silver row by row
           (null and 0.00 kept apart), counts and sums per branch / Poland against the build stage, spot rows

Output: $DEV_OUTPUT_DIR/nfz_contracts_entity_trial.json and at most 4 annotations.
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
    "nfz_contracts_agreement": (
        "nfz_contracts_agreements",
        "agreement_id",
        [
            "agreement_id",
            "contract_year",
            "branch_code",
            "voivodeship_key",
            "service_type_code",
            "provider_code",
            "updated_at",
            "raw_sha256",
        ],
    ),
    "nfz_contracts_provider": (
        "nfz_contracts_providers",
        "branch_code || '|' || provider_code",
        ["branch_code", "provider_code", "voivodeship_key", "first_contract_year", "last_contract_year", "agreements"],
    ),
}
BUILD_MODEL = "poc_build_nfz_contracts"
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
    report["map_rows"] = q(con, "select count(*) from map_geo where source_system = 'nfz_contracts'")[0][0]

    replace: dict[str, str] = {map_rel: "map_geo"}
    report["silver_from"] = {}
    # agreements first: the providers model refs it
    for silver in ("nfz_contracts_agreements", "nfz_contracts_providers"):
        rel = models[silver]["relation"]
        if exists(con, rel):
            report["silver_from"][silver] = "production"
        else:
            sql = models[silver]["sql"]
            for a, b in replace.items():
                sql = sql.replace(a, b)
            con.execute(f"create table local_{silver} as " + sql)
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
        r["duplicate_key"] = q(con, f"select count(*) from (select {key} from {table} group by 1 having count(*) > 1)")[
            0
        ][0]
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
        r["voivodeship_levels"] = dict(
            zip(
                ["terc", "_X"],
                q(
                    con,
                    "select count(*) filter (where voivodeship_key like 'TERC:%'), "
                    f"count(*) filter (where voivodeship_key = '_X') from {table}",
                )[0],
                strict=True,
            )
        )
        r["columns"] = len(q(con, f"describe {table}"))
        report[table] = (r, src)
        if r["rows"] != r["silver_rows"]:
            problems.append(f"{table}: rows differ from Silver")
        if r["duplicate_key"]:
            problems.append(f"{table}: duplicate key")
        if any(r["nulls"].values()):
            problems.append(f"{table}: nulls in not_null columns")
        if r["voivodeship_levels"]["_X"]:
            problems.append(f"{table}: unmapped branch codes")

    ag, ag_src = report["nfz_contracts_agreement"]
    pr, _ = report["nfz_contracts_provider"]
    report["nfz_contracts_agreement"] = ag
    report["nfz_contracts_provider"] = pr

    ag["by_year"] = s(q(con, "select contract_year, count(*) from nfz_contracts_agreement group by 1 order by 1"))
    ag["amount_kinds"] = dict(
        zip(
            ["null", "zero", "positive", "negative"],
            q(
                con,
                "select count(*) filter (where amount_pln is null), count(*) filter (where amount_pln = 0), "
                "count(*) filter (where amount_pln > 0), count(*) filter (where amount_pln < 0) "
                "from nfz_contracts_agreement",
            )[0],
            strict=True,
        )
    )
    ag["differs_from_silver"] = q(
        con,
        f"""
        select count(*) from nfz_contracts_agreement g full join {ag_src} s using (agreement_id)
        where g.agreement_id is null or s.agreement_id is null
           or g.amount_pln is distinct from s.amount_pln or g.provider_code is distinct from s.provider_code
           or g.service_type_code is distinct from s.service_type_code or g.contract_year is distinct from s.contract_year
           or g.branch_code is distinct from s.branch_code or g.updated_at is distinct from s.updated_at
        """,
    )[0][0]
    ag["branch_map"] = s(
        q(con, "select branch_code, voivodeship_key from nfz_contracts_agreement group by all order by 1")
    )
    if ag["differs_from_silver"]:
        problems.append("nfz_contracts_agreement: values differ from Silver")

    build_rel = models[BUILD_MODEL]["relation"]
    if exists(con, build_rel):
        report["build_from"] = "production"
        build = build_rel
    else:
        con.execute("create table local_build as " + sub(models[BUILD_MODEL]["sql"]))
        report["build_from"] = "compiled on the trial's Silver"
        build = "local_build"

    vs = q(
        con,
        f"""
        with e as (
            select voivodeship_key as k, contract_year as y, count(*) as agreements,
                   count(distinct branch_code || ':' || provider_code) as providers, sum(amount_pln) as amount
            from nfz_contracts_agreement group by 1, 2
            union all
            select 'PL', contract_year, count(*), count(distinct branch_code || ':' || provider_code), sum(amount_pln)
            from nfz_contracts_agreement group by 2
        ),
        b as (
            select geography_key as k, year(date_key) as y,
                   max(value) filter (where measure_key like '%:agreements') as agreements,
                   max(value) filter (where measure_key like '%:providers') as providers,
                   max(value) filter (where measure_key like '%:contracted_amount') as amount
            from {build} group by 1, 2
        )
        select coalesce(e.k, b.k), coalesce(e.y, b.y), e.agreements, b.agreements, e.providers, b.providers,
               e.amount, b.amount
        from e full join b on e.k = b.k and e.y = b.y
        where e.agreements is distinct from b.agreements or e.providers is distinct from b.providers
           or abs(coalesce(cast(e.amount as double), 0) - coalesce(b.amount, 0)) > 0.01
           or (e.amount is null) <> (b.amount is null)
        order by 1, 2
        """,
    )
    report["vs_build_differences"] = s(vs[:20])
    report["vs_build_difference_count"] = len(vs)
    if vs:
        problems.append("entity counts or sums differ from the build stage")

    # providers: equal to a recount from the entity agreements
    pr["differs_from_agreements"] = q(
        con,
        """
        with c as (
            select branch_code, provider_code, min(contract_year) f, max(contract_year) l,
                   count(distinct contract_year) y, count(*) n
            from nfz_contracts_agreement group by 1, 2
        )
        select count(*) from c full join nfz_contracts_provider p using (branch_code, provider_code)
        where c.n is distinct from p.agreements or c.f is distinct from p.first_contract_year
           or c.l is distinct from p.last_contract_year or c.y is distinct from p.contract_years
        """,
    )[0][0]
    if pr["differs_from_agreements"]:
        problems.append("nfz_contracts_provider: differs from a recount of the agreements")

    report["spot"] = {
        "pl_2025": s(
            q(
                con,
                "select count(*), count(distinct branch_code || ':' || provider_code), sum(amount_pln) "
                "from nfz_contracts_agreement where contract_year = 2025",
            )
        ),
        "mazowieckie_2025_by_service_type": s(
            q(
                con,
                "select service_type_code, any_value(service_type_name), count(*), sum(amount_pln) "
                "from nfz_contracts_agreement where contract_year = 2025 and voivodeship_key = 'TERC:14' "
                "group by 1 order by 4 desc nulls last limit 5",
            )
        ),
        "largest_2025": s(
            q(
                con,
                "select agreement_id, branch_code, agreement_code, service_type_code, amount_pln, provider_code "
                "from nfz_contracts_agreement where contract_year = 2025 order by amount_pln desc nulls last limit 3",
            )
        ),
        "providers_multi_year": q(con, "select count(*) from nfz_contracts_provider where contract_years > 1")[0][0],
    }

    report["seconds"] = round(time.monotonic() - t0)
    report["problems"] = problems
    (OUT / "nfz_contracts_entity_trial.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))
    annotate(
        "error" if problems else "notice",
        "nfz contracts entity trial: summary",
        {
            "problems": problems,
            "seconds": report["seconds"],
            "silver_from": report["silver_from"],
            "build_from": report["build_from"],
            "map_rows": report["map_rows"],
            "vs_build_difference_count": report["vs_build_difference_count"],
            "vs_build_differences": report["vs_build_differences"][:5],
            **{
                k: {x: report[k][x] for x in ("rows", "silver_rows", "duplicate_key", "nulls", "voivodeship_levels")}
                for k in TABLES
            },
        },
    )
    annotate("notice", "nfz contracts entity trial: agreements", {k: v for k, v in ag.items() if k not in ("nulls",)})
    annotate(
        "notice",
        "nfz contracts entity trial: providers and spot values",
        {"providers": {k: v for k, v in pr.items() if k != "nulls"}, "spot": report["spot"]},
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
