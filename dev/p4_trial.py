"""Dev trial of Gold redesign P4 PR 1 + PR 2 (#3668): subject-area assignment of every measure.

1. `dbt build --target prod` of the seeds subject_area and domain, the models indicator_subject and poc_dim_indicator
   and their tests (with the new singular tests), with the dbt var gold_schema = zz_dev_p4a (the only namespace
   written) and `--defer --state` a manifest parsed with the production namespaces, so dim_measure, unit, kpi and the
   other inputs are read from production.
2. Read-only checks (ops.gold_keys.connect(), R2 READ_ONLY):
   a. scratch dim_indicator: one row per activated measure of production dim_measure (+ _Z, _U), every row with a
      subject_area; every column it had before equal to production dim_indicator (EXCEPT ALL both ways);
   b. coverage of the curated feed per source: measures and series with a subject area vs _U;
   c. the per-block (D35) measures (gold.<source>_measures of every per-block source): the same rule (longest pattern
      of the measure's source) applied to every measure, ties counted (must be 0), coverage per source;
   d. contract v1/v2: catalog/dim_domain.parquet from the scratch gold.domain (publish.catalog_table) equals production
      gold.domain in rows, columns and types; catalog.json `domains` from this branch's seed equals origin/main's.
3. The scratch namespace is dropped (writable attach of the scratch namespace only).
Exit 1 when a check fails. Deleted before the merge.
"""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parent.parent
WAREHOUSE = ROOT / "warehouse"
sys.path.insert(0, str(ROOT))

from ingestion.common.report import annotate  # noqa: E402
from ops import gold_keys  # noqa: E402
from warehouse.build import TOPICS  # noqa: E402

SCRATCH = "zz_dev_p4a"
STATE = Path("/tmp/p4a_state")
WAITING = [
    f"poc_build_{b}"
    for b in (
        "cez_open_data", "epo_statistics", "gus_nsp2021", "gus_psr2020", "internet_gov_broadband", "nid_monuments",
        "osm_poland", "senat",
    )
]  # fmt: skip
BASE_VARS = {"topics": TOPICS, "waiting_blocks": WAITING}
VARS = {**BASE_VARS, "gold_schema": SCRATCH}
NODES = ["subject_area", "domain", "indicator_subject", "poc_dim_indicator"]
SINGULAR = [
    "domain_subject_area", "indicator_subject_domain", "indicator_subject_pattern_ties", "dim_indicator_kpi_subject",
    "dim_indicator_published_kpi_subject", "dim_indicator_subject_unassigned",
]  # fmt: skip
WARN_ONLY = {"dim_indicator_subject_unassigned", "dim_indicator_unknown_share"}
OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
failures: list[str] = []
notes: dict = {}


def dbt(*args: str, variables: dict | None = None, defer: bool = True) -> int:
    command = ["dbt", *args, "--target", "prod", "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE)]
    command += ["--vars", json.dumps(variables if variables is not None else VARS)]
    if defer:
        command += ["--defer", "--state", str(STATE)]
    print("$", " ".join(a for a in command if not a.startswith("{")), flush=True)
    started = time.time()
    code = subprocess.run(command, cwd=WAREHOUSE, check=False).returncode
    print(f"  exit {code} after {time.time() - started:.0f} s", flush=True)
    return code


def results() -> dict[str, dict]:
    data = json.loads((WAREHOUSE / "target" / "run_results.json").read_text())["results"]
    return {
        r["unique_id"].split(".", 2)[-1]: {
            "status": r["status"],
            "seconds": round(r.get("execution_time") or 0),
            "failures": r.get("failures"),
            "message": (r.get("message") or "")[:300],
        }
        for r in data
    }


def rows(con, sql: str, params=None) -> list[tuple]:
    return con.execute(sql, params or []).fetchall()


def check(name: str, ok: bool, detail) -> None:
    notes[name] = {"ok": ok, "detail": detail}
    print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str)[:3000], flush=True)
    if not ok:
        failures.append(name)


def coverage_rows(local, table: str) -> list[tuple]:
    return rows(
        local,
        f"""select source_system, count(*) as measures,
                   count(*) filter (where subject_area <> '_U') as measures_assigned,
                   sum(series) as series,
                   coalesce(sum(series) filter (where subject_area <> '_U'), 0) as series_assigned
            from {table} group by 1 order by 1""",
    )


def per_block(con) -> None:
    """2c: the assignment rule over every per-block measure (gold.<source>_measures)."""
    import duckdb

    from warehouse import observations

    local = duckdb.connect()
    subj = con.execute(f"select * from r2.{SCRATCH}.indicator_subject").to_arrow_table()
    dom = con.execute(f"select domain_key, subject_area from r2.{SCRATCH}.domain").to_arrow_table()
    local.register("subj_a", subj)
    local.register("dom_a", dom)
    local.execute("create table subj as select * from subj_a")
    local.execute("create table dom as select * from dom_a")
    local.execute("create table m (source_system varchar, block_id varchar, measure_key varchar, series bigint)")
    tables = {}
    errors = {}
    for source in sorted(observations.SOURCES):
        table = observations.table_ids(source)["measures"][1]
        try:
            arrow = con.execute(
                f"select source_system, block_id, measure_key, series from r2.gold.{table}"
            ).to_arrow_table()
        except Exception as exc:  # report and go on
            errors[source] = f"{type(exc).__name__}: {str(exc)[:200]}"
            continue
        local.register("one", arrow)
        local.execute("insert into m select * from one")
        local.unregister("one")
        tables[source] = arrow.num_rows
    notes["2c per-block measures read (source: rows)"] = tables
    if errors:
        notes["2c per-block tables not read"] = errors
        notes["2c gold tables named *_measures"] = [
            r[0]
            for r in rows(
                con,
                "select table_name from information_schema.tables where table_catalog = 'r2' and "
                "table_schema = 'gold' and table_name like '%\\_measures' escape '\\' order by 1",
            )
        ]
    local.execute(
        """create table matched as
           select m.source_system, m.measure_key, s.domain_key, length(coalesce(s.measure_key_pattern, '')) as l,
                  coalesce(s.measure_key_pattern, '') as p
           from m join subj as s
             on m.source_system = s.source_system
            and m.measure_key like coalesce(nullif(s.measure_key_pattern, ''), '%')"""
    )
    ties = rows(
        local,
        """with lo as (select *, max(l) over (partition by measure_key) as mx from matched)
           select source_system, measure_key, list(p || ' -> ' || domain_key order by p) from lo where l = mx
           group by 1, 2 having count(*) > 1 order by 1, 2""",
    )
    check("2c per-block measures: no pattern ties", not ties, {"ties": len(ties), "first": ties[:20]})
    local.execute(
        """create table assigned as
           select m.*, coalesce(d.subject_area, '_U') as subject_area
           from m
           left join (select measure_key, arg_max(domain_key, l) as domain_key from matched group by 1) as x
             using (measure_key)
           left join dom as d on x.domain_key = d.domain_key"""
    )
    cov = coverage_rows(local, "assigned")
    notes["2c per-block coverage (source, measures, assigned, series, series assigned)"] = cov
    notes["2c per-block by subject (source, subject, measures, series)"] = rows(
        local,
        "select source_system, subject_area, count(*), sum(series) from assigned group by 1, 2 order by 1, 3 desc",
    )
    notes["2c per-block unassigned blocks (source, block, measures, series)"] = rows(
        local,
        """select source_system, block_id, count(*), sum(series) from assigned where subject_area = '_U'
           group by 1, 2 order by 4 desc limit 60""",
    )
    total = rows(local, "select count(*), count(*) filter (where subject_area <> '_U') from assigned")[0]
    notes["2c per-block total (measures, assigned)"] = total


def domain_contract(con) -> None:
    """2d: the published domain files do not change."""
    import pyarrow as pa

    from warehouse import publish

    prod = con.execute("select * from r2.gold.domain order by domain_key").to_arrow_table()
    scratch = con.execute(f"select * from r2.{SCRATCH}.domain order by domain_key").to_arrow_table()
    out = publish.catalog_table("dim_domain", scratch)
    check(
        "2d catalog/dim_domain.parquet: the same rows, columns and types as production gold.domain",
        out.schema.equals(prod.schema) and out.equals(prod),
        {"prod": str(prod.schema), "scratch_published": str(out.schema), "rows": [prod.num_rows, out.num_rows],
         "scratch_columns": scratch.column_names},
    )  # fmt: skip
    main_csv = subprocess.run(
        ["git", "show", "origin/main:warehouse/seeds/domain.csv"], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout
    if not main_csv:
        subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", "main"], cwd=ROOT, check=False)
        main_csv = subprocess.run(
            ["git", "show", "FETCH_HEAD:warehouse/seeds/domain.csv"], cwd=ROOT, capture_output=True, text=True,
            check=False,
        ).stdout  # fmt: skip
    before = [
        {**d, "parent_key": d["parent_key"] or None, "sort": int(d["sort"])}
        for d in csv.DictReader(io.StringIO(main_csv))
    ]
    after = publish.catalog_json([], "x")["domains"]
    check("2d catalog.json domains: identical to origin/main's", bool(before) and before == after,
          {"rows": [len(before), len(after)], "keys": sorted(after[0]) if after else None})  # fmt: skip
    del pa


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = None
    try:
        dbt("parse", variables=BASE_VARS, defer=False)
        STATE.mkdir(parents=True, exist_ok=True)
        shutil.copy(WAREHOUSE / "target" / "manifest.json", STATE / "manifest.json")

        code = dbt("build", "--select", *NODES, *SINGULAR)
        found = results()
        bad = {
            n: r for n, r in found.items()
            if r["status"] not in ("success", "pass")
            and not (any(n.endswith(w) or f".{w}" in n for w in WARN_ONLY) and r["status"] == "warn")
        }  # fmt: skip
        warned = {n: r for n, r in found.items() if r["status"] == "warn"}
        check("1 dbt build into scratch (seeds, models, tests)", code == 0 and not bad,
              {"exit": code, "nodes": len(found), "not_passed": bad,
               "models": {n: (r["status"], r["seconds"]) for n, r in found.items()
                          if n.split(".")[-1] in NODES}})  # fmt: skip
        notes["1 warnings"] = warned

        con = gold_keys.connect()
        prod_measures = rows(con, "select count(*) from r2.gold.dim_measure where activated")[0][0]
        counts = rows(
            con,
            f"""select count(*), count(distinct measure_key), count(*) filter (where is_special),
                       count(*) filter (where subject_area is null or domain_key is null or feed is null),
                       count(*) filter (where not is_special and subject_area = '_U')
                from r2.{SCRATCH}.dim_indicator""",
        )[0]
        missing = rows(
            con,
            f"""select count(*) from r2.gold.dim_measure as m where activated and not exists
                (select 1 from r2.{SCRATCH}.dim_indicator as i where i.measure_key = m.measure_key)""",
        )[0][0]
        check("2a every activated measure has one dim_indicator row with a subject_area or _U",
              counts[0] == prod_measures + 2 and counts[1] == counts[0] and counts[2] == 2 and counts[3] == 0
              and missing == 0,
              {"activated_measures_prod": prod_measures, "rows": counts[0], "distinct": counts[1],
               "special": counts[2], "null_subject": counts[3], "unassigned": counts[4],
               "missing": missing})  # fmt: skip
        old_cols = [
            r[0] for r in rows(
                con, "select column_name from information_schema.columns where table_catalog = 'r2' and "
                     "table_schema = 'gold' and table_name = 'dim_indicator' order by ordinal_position")
        ]  # fmt: skip
        cols = ", ".join(old_cols)
        left = rows(con, f"select count(*) from (select {cols} from r2.gold.dim_indicator except all "
                         f"select {cols} from r2.{SCRATCH}.dim_indicator)")[0][0]  # fmt: skip
        right = rows(con, f"select count(*) from (select {cols} from r2.{SCRATCH}.dim_indicator except all "
                          f"select {cols} from r2.gold.dim_indicator)")[0][0]  # fmt: skip
        sample = rows(con, f"select measure_key from (select {cols} from r2.{SCRATCH}.dim_indicator except all "
                           f"select {cols} from r2.gold.dim_indicator) limit 10")  # fmt: skip
        check("2a dim_indicator columns of production unchanged (EXCEPT ALL both ways)", left == 0 and right == 0,
              {"columns": len(old_cols), "prod_only": left, "scratch_only": right, "sample": sample})  # fmt: skip
        notes["2b curated coverage (source, measures, assigned, series, series assigned)"] = rows(
            con,
            f"""select i.source_system, count(*), count(*) filter (where i.subject_area <> '_U'), sum(m.series),
                       coalesce(sum(m.series) filter (where i.subject_area <> '_U'), 0)
                from r2.{SCRATCH}.dim_indicator as i join r2.gold.dim_measure as m using (measure_key)
                where not i.is_special group by 1 order by 1""",
        )
        notes["2b curated by subject (subject, measures)"] = rows(
            con, f"select subject_area, count(*) from r2.{SCRATCH}.dim_indicator where not is_special "
                 f"group by 1 order by 2 desc")  # fmt: skip
        notes["2b curated published-KPI measures (measures, unassigned)"] = rows(
            con,
            f"""select count(*), count(*) filter (where i.subject_area = '_U')
                from r2.{SCRATCH}.dim_indicator as i
                where not is_special and exists (select 1 from r2.gold.kpi as k where k.status = 'published'
                  and list_contains(string_split(trim(i.kpi_keys, '|'), '|'), k.kpi_key))""",
        )[0]
        notes["2b seeds (indicator_subject rows, sources; subject areas; domain rows with a subject)"] = rows(
            con,
            f"""select (select count(*) from r2.{SCRATCH}.indicator_subject),
                       (select count(distinct source_system) from r2.{SCRATCH}.indicator_subject),
                       (select count(*) from r2.{SCRATCH}.subject_area),
                       (select count(*) filter (where subject_area is not null) from r2.{SCRATCH}.domain)""",
        )[0]
        per_block(con)
        domain_contract(con)
    except Exception as exc:
        traceback.print_exc()
        failures.append(f"trial stopped: {type(exc).__name__}: {str(exc)[:500]}")
    finally:
        if con is not None:
            con.close()
        (OUT / "p4_trial.json").write_text(json.dumps(notes, indent=1, default=str))
        drop_scratch()
    print(json.dumps(notes, default=str), flush=True)
    short = {k: v["ok"] if isinstance(v, dict) and "ok" in v else "note" for k, v in notes.items()}
    annotate("notice", "p4 trial: checks", short)
    annotate("notice", "p4 trial: build", {k: notes[k] for k in notes if k.startswith(("1 ", "2a"))})
    annotate("notice", "p4 trial: curated", {k: notes[k] for k in notes if k.startswith("2b")})
    annotate("notice", "p4 trial: per-block coverage",
             {k: notes[k] for k in notes if k.startswith("2c per-block coverage") or k.startswith("2c per-block total")
              or k.startswith("2c per-block measures:")})  # fmt: skip
    annotate("notice", "p4 trial: contract", {k: notes[k] for k in notes if k.startswith("2d")})
    annotate("error" if failures else "notice", "p4 trial: result", failures or "every check passed")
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
            left.append(f"{table}: {str(exc)[:120]}")
    try:
        con.execute(f'DROP SCHEMA r2."{SCRATCH}"')
        schema = "dropped"
    except Exception as exc:
        schema = f"left: {str(exc)[:160]}"
    notes["3 scratch dropped"] = {"tables": dropped, "left": left, "schema": schema}
    print("scratch", notes["3 scratch dropped"], flush=True)
    if left:
        failures.append("3 scratch tables left")


if __name__ == "__main__":
    sys.exit(main())
