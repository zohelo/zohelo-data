"""Dev trial of Gold redesign P3 PR 2 (#3652): seed age, gold.dim_age, dim_sex with _X, gold_stage.map_sex and map_age.

1. `dbt build --target prod --select map_sex map_age` with the dbt var gold_stage_schema = zz_dev_p3age (the two
   models and their generic tests; the relationships tests read production gold.source). Only the scratch namespace
   is written; the script drops its tables at the end.
2. `dbt compile` of poc_dim_age, poc_dim_sex and the singular tests; the compiled SELECTs run read-only (R2 attached
   READ_ONLY) with the seeds age and sex read from this checkout's CSV files (gold.age does not exist in production
   yet, gold.sex has no _X yet) and map_sex / map_age from the scratch tables.
3. Check C: per source, the series whose sex or age slot holds a code with an exact row, out of the series of the
   slots the maps cover (dbt sources from gold.dim_series, GUS BDL and GUS DBW from their per-block _series; Eurostat
   per-block counts come with PR 4's run summary, by the architect's decision).
Exit 1 when an error check fails. Deleted before the merge.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "warehouse"
sys.path.insert(0, str(ROOT))

from ingestion.common.report import annotate  # noqa: E402
from ops import gold_keys  # noqa: E402
from warehouse.build import TOPICS  # noqa: E402

SCRATCH = "zz_dev_p3age"
WAITING = [
    f"poc_build_{b}"
    for b in (
        "cez_open_data", "epo_statistics", "gus_nsp2021", "gus_psr2020", "internet_gov_broadband", "nid_monuments",
        "osm_poland", "senat",
    )
]  # fmt: skip
VARS = {"topics": TOPICS, "gold_stage_schema": SCRATCH, "waiting_blocks": WAITING}
COMPILED = WAREHOUSE / "target" / "compiled" / "zohelo"
TESTS = {"age_key_bounds": "error", "age_bounds_unique": "error", "map_promotion_keys": "error",
         "map_exact_synonyms": "warn"}  # fmt: skip
SPECIAL = ("_T", "_Z", "_U", "_X")
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))


def dbt(*args: str) -> int:
    command = ["dbt", *args, "--target", "prod", "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE)]
    command += ["--vars", json.dumps(VARS)]
    print("$", " ".join(command[:8]), flush=True)
    return subprocess.run(command, cwd=WAREHOUSE, check=False).returncode


def relation(schema: str, table: str) -> re.Pattern[str]:
    return re.compile(rf'"?r2"?\s*\.\s*"?{schema}"?\s*\.\s*"?{table}"?(?![a-z0-9_])')


def local(sql: str) -> str:
    sql = relation("gold", "age").sub("seed_age", sql)
    sql = relation("gold", "sex").sub("seed_sex", sql)
    sql = relation("gold", "dim_age").sub("new_dim_age", sql)
    return relation("gold", "dim_sex").sub("new_dim_sex", sql)


def rows(con, sql: str) -> list[tuple]:
    return con.sql(sql).fetchall()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    report: dict = {}

    # 1. build the maps into scratch
    code = dbt("build", "--select", "map_sex", "map_age", "--exclude", "map_promotion_keys", "map_exact_synonyms")
    results = json.loads((WAREHOUSE / "target" / "run_results.json").read_text())["results"]
    report["build"] = {"exit": code, "nodes": {r["unique_id"].split(".")[-1]: r["status"] for r in results}}
    annotate("notice" if code == 0 else "error", "p3 age trial: dbt build map_sex map_age", report["build"])
    if code != 0:
        failures.append(f"dbt build exit {code}")

    # 2. compile the gold models and singular tests
    code = dbt("compile", "--select", "poc_dim_age", "poc_dim_sex", *TESTS)
    if code != 0:
        failures.append(f"dbt compile exit {code}")
    con = gold_keys.connect()
    try:
        con.execute(
            f"create temp table seed_age as select * from read_csv('{WAREHOUSE}/seeds/age.csv', header = true, "
            "types = {'age_from': 'INTEGER', 'age_to': 'INTEGER', 'sort': 'INTEGER'})"
        )
        con.execute(f"create temp table seed_sex as select * from read_csv('{WAREHOUSE}/seeds/sex.csv', header = true)")
        for model, table in (("poc_dim_age", "new_dim_age"), ("poc_dim_sex", "new_dim_sex")):
            sql = local((COMPILED / "models" / "gold" / f"{model}.sql").read_text(encoding="utf-8"))
            con.execute(f"create temp table {table} as {sql}")
        maps = {d: f"r2.{SCRATCH}.map_{d}" for d in ("sex", "age")}
        report["maps"] = {
            d: rows(con, f"select source_system, match_type, count(*) from {t} group by all order by 1, 2")
            for d, t in maps.items()
        }
        report["map_rows"] = {d: rows(con, f"select count(*) from {t}")[0][0] for d, t in maps.items()}
        report["seed_age"] = rows(
            con,
            "select count(*), count(distinct age_key), count(*) filter (where age_key in ('_T','_Z','_U','_X')), "
            "count(*) filter (where age_to is null and age_key not like '\\_%' escape '\\') from seed_age",
        )[0]
        for name, table, key in (("dim_age", "new_dim_age", "age"), ("dim_sex", "new_dim_sex", "sex")):
            total, keys, sks, special, inferred = rows(
                con,
                f"select count(*), count(distinct {key}_key), count(distinct {key}_sk), count(*) filter "
                f"(where is_special), count(*) filter (where is_inferred) from {table}",
            )[0]
            report[name] = {"rows": total, "keys": keys, "sks": sks, "special": special, "inferred": inferred}
            if not total == keys == sks or inferred:
                failures.append(f"{name}: keys not unique or inferred rows ({report[name]})")
        report["dim_sex_special"] = rows(con, "select sex_key from new_dim_sex where is_special order by 1")
        report["dim_age_units"] = rows(con, "select age_unit, count(*) from new_dim_age group by 1 order by 1")
        bad_unit = rows(con, "select count(*) from new_dim_age where not is_special and age_unit not in ('Y','M','D')")
        if bad_unit[0][0]:
            failures.append("dim_age: age_unit outside Y, M, D")
        report["tests"] = {}
        for test, severity in TESTS.items():
            sql = local((COMPILED / "tests" / f"{test}.sql").read_text(encoding="utf-8"))
            found = rows(con, sql)
            report["tests"][test] = len(found)
            if found:
                print(test, found[:20])
                if severity == "error":
                    failures.append(f"test {test}: {len(found)} rows")
        annotate("notice", "p3 age trial: models and tests", {k: report[k] for k in report if k != "maps"})
        annotate("notice", "p3 age trial: map rows by source and match type", report["maps"])

        # 3. check C (and the same for sex) against production series
        pairs = {
            "dbt": """select source_system, case when source_system = 'gus_bdl' then block_id || ':' || e.key
                             else e.key end as dim, e.value as code, count(*) as series
                      from (select source_system, block_id, unnest(map_entries(json_transform(breakdown_json,
                            '"MAP(VARCHAR, VARCHAR)"'))) as e from r2.gold.dim_series
                            where breakdown_json is not null and breakdown_json <> '{}')
                      group by all""",
            "gus_bdl": """with c as (select block_id, breakdown_json, count(*) as n from r2.gold.gus_bdl_series
                                    group by all)
                          select 'gus_bdl' as source_system, block_id || ':' || e.key as dim, e.value as code,
                                 sum(n) as series
                          from (select block_id, n, unnest(map_entries(json_transform(breakdown_json,
                                '"MAP(VARCHAR, VARCHAR)"'))) as e from c) group by all""",
            "gus_dbw": """select 'gus_dbw' as source_system, e.key as dim, e.value as code, count(*) as series
                          from (select unnest(map_entries(json_transform(breakdown_json,
                                '"MAP(VARCHAR, VARCHAR)"'))) as e from r2.gold.gus_dbw_series) as s
                          where e.key in (select source_dimension from r2.{scratch}.map_age
                                          where source_system = 'gus_dbw'
                                          union select source_dimension from r2.{scratch}.map_sex
                                          where source_system = 'gus_dbw')
                          group by all""",
        }
        checks = {}
        for name, sql in pairs.items():
            try:
                con.execute(f"create or replace temp table pairs as {sql.replace('{scratch}', SCRATCH)}")
                for d, t in maps.items():
                    found = rows(
                        con,
                        f"""with dims as (select distinct source_system, source_dimension from {t}),
                        slot as (select p.* from pairs as p join dims as m
                                 on p.source_system = m.source_system and p.dim = m.source_dimension)
                        select s.source_system, sum(s.series) as slot_series,
                               sum(s.series) filter (where m.match_type = 'exact') as exact,
                               sum(s.series) filter (where m.match_type <> 'exact') as other_rows,
                               sum(s.series) filter (where m.match_type is null) as no_row,
                               round(sum(s.series) filter (where m.match_type = 'exact') / sum(s.series), 3) as share
                        from slot as s left join {t} as m on s.source_system = m.source_system
                             and s.dim = m.source_dimension and s.code = m.source_code
                        group by 1 order by 1""",
                    )
                    checks[f"{name} {d}"] = found
                    no_row = rows(
                        con,
                        f"""with dims as (select distinct source_system, source_dimension from {t})
                        select p.source_system, p.dim, p.code, sum(p.series) as series from pairs as p
                        join dims as m on p.source_system = m.source_system and p.dim = m.source_dimension
                        where not exists (select 1 from {t} as x where x.source_system = p.source_system
                                          and x.source_dimension = p.dim and x.source_code = p.code)
                        group by all order by series desc limit 25""",
                    )
                    checks[f"{name} {d} codes without a row (top 25)"] = no_row
                mine = {k: v for k, v in checks.items() if k.startswith(name)}
                annotate("notice", f"p3 age trial: check C {name}", mine)
            except Exception as exc:
                annotate("warning", f"p3 age trial: check C {name}", f"{type(exc).__name__}: {str(exc)[:600]}")
                traceback.print_exc()
        report["check_c"] = checks
    finally:
        (OUT / "p3_age_trial.json").write_text(json.dumps(report, indent=1, default=str))
        print(json.dumps(report, indent=1, default=str))
        drop_scratch()

    annotate("error" if failures else "notice", "p3 age trial: result", failures or "all error checks passed")
    return 1 if failures else 0


def drop_scratch() -> None:
    """Drop the trial's tables (a writable attach of the catalogue; only the scratch namespace is touched)."""
    import duckdb

    from ingestion.common.r2 import req

    con = duckdb.connect(":memory:")
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL iceberg; LOAD iceberg;")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").strip("/")
    con.execute("CREATE SECRET r2_catalog (TYPE iceberg, TOKEN ?)", [req("STORAGE_LAKEHOUSE_CATALOG_WRITE_TOKEN")])
    con.execute(
        "CREATE SECRET r2_files (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    con.execute(
        "ATTACH ? AS r2 (TYPE iceberg, SECRET r2_catalog, ENDPOINT ?)",
        [req("STORAGE_LAKEHOUSE_CATALOG_NAME"), req("STORAGE_LAKEHOUSE_CATALOG_URL")],
    )
    dropped, left = [], []
    tables = con.sql(
        f"select table_name from information_schema.tables where table_catalog = 'r2' and table_schema = '{SCRATCH}'"
    ).fetchall()
    for (table,) in tables:
        try:
            con.execute(f'DROP TABLE r2."{SCRATCH}"."{table}"')
            dropped.append(table)
        except Exception as exc:
            left.append(f"{table}: {exc}"[:200])
    try:
        con.execute(f'DROP SCHEMA r2."{SCRATCH}"')
        dropped.append(f"schema {SCRATCH}")
    except Exception as exc:
        left.append(f"schema: {exc}"[:200])
    annotate("warning" if left else "notice", "p3 age trial: scratch dropped", {"dropped": dropped, "left": left})


if __name__ == "__main__":
    sys.exit(main())
