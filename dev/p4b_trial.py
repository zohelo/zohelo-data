"""Dev trial of Gold redesign P4 PR 2b (#3670): subject areas for the remaining _U measures + #3669 review follow-ups.

1. `dbt build --target prod` of the model indicator_subject (this branch's rows) and poc_dim_indicator with their
   tests and the subject tests (with the new dim_indicator_kpi_subgroup_subject), with the dbt var gold_schema =
   zz_dev_p4b (the only namespace written) and `--defer --state` a manifest parsed with the production namespaces, so
   dim_measure, domain, kpi, unit and the other inputs are read from production.
2. Read-only checks (ops.gold_keys.connect(), R2 READ_ONLY):
   a. scratch dim_indicator: one row per activated measure of production dim_measure (+ _Z, _U), no measure '_U'; every
      column equal to production dim_indicator (EXCEPT ALL both ways) except domain_key and subject_area, and those
      differ only on measures that are '_U' in production;
   b. curated coverage per source (measures, series) and the published-KPI measures;
   c. the per-block (D35) measures (gold.<source>_measures): the same rule over every measure, ties (must be 0),
      unassigned (must be 0), coverage per source;
   d. the new test bites: its SQL over scratch dim_indicator with one KPI measure moved to another subject returns
      that row.
3. The scratch namespace is dropped (writable attach of the scratch namespace only).
Exit 1 when a check fails. Deleted before the merge.
"""

from __future__ import annotations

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

SCRATCH = "zz_dev_p4b"
STATE = Path("/tmp/p4b_state")
WAITING = [
    f"poc_build_{b}"
    for b in (
        "cez_open_data", "epo_statistics", "gus_nsp2021", "gus_psr2020", "internet_gov_broadband", "nid_monuments",
        "osm_poland", "senat",
    )
]  # fmt: skip
BASE_VARS = {"topics": TOPICS, "waiting_blocks": WAITING}
VARS = {**BASE_VARS, "gold_schema": SCRATCH}
NODES = ["indicator_subject", "poc_dim_indicator"]
SINGULAR = [
    "domain_subject_area", "indicator_subject_domain", "indicator_subject_pattern_ties", "dim_indicator_kpi_subject",
    "dim_indicator_published_kpi_subject", "dim_indicator_subject_unassigned", "dim_indicator_kpi_subgroup_subject",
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
    check("2c per-block measures: none unassigned", total[0] > 0 and total[0] == total[1],
          {"measures": total[0], "assigned": total[1]})  # fmt: skip
    notes["2c per-block MIPS_SA and PRESERVE by subject (block, subject, measures)"] = rows(
        local,
        """select block_id, subject_area, count(*) from assigned where block_id in ('MIPS_SA', 'PRESERVE')
           group by 1, 2 order by 1, 2""",
    )
    notes["2c per-block gus_dbw blocks of #3670 (block, subject)"] = rows(
        local,
        """select distinct block_id, subject_area from assigned where source_system = 'gus_dbw' and (
             block_id like '1602\\_132%' escape '\\' or block_id in ('1136_1007_212_4', '1012_630_93_4',
             '1012_630_98_4', '235_912_94_4', '240_912_94_4')) order by 1""",
    )


def test_bites(con) -> None:
    """2d: the compiled SQL of tests/dim_indicator_kpi_subgroup_subject.sql over scratch dim_indicator returns nothing,
    and returns the row when one KPI measure is moved to another subject area (red-green on real rows)."""
    import re

    compiled = next((WAREHOUSE / "target" / "compiled").rglob("dim_indicator_kpi_subgroup_subject.sql"), None)
    if compiled is None:
        check("2d compiled test found", False, "no compiled SQL")
        return
    sql = compiled.read_text()
    relation = re.compile(r'"?r2"?\."?' + SCRATCH + r'"?\."?dim_indicator"?')
    if not relation.search(sql):
        check("2d compiled test reads scratch dim_indicator", False, sql[:1500])
        return
    green = rows(con, f"select count(*) from ({sql})")[0][0]
    victim = rows(
        con,
        f"""select measure_key, subject_area from r2.{SCRATCH}.dim_indicator
            where not is_special and kpi_keys is not null and subject_area <> '_U' order by measure_key limit 1""",
    )[0]
    other = "prices" if victim[1] != "prices" else "health"
    moved = (
        f"(select * replace (case when measure_key = '{victim[0]}' then '{other}' else subject_area end "
        f"as subject_area) from r2.{SCRATCH}.dim_indicator)"
    )
    red = rows(con, f"select measure_key from ({relation.sub(moved, sql)})")
    check("2d dim_indicator_kpi_subgroup_subject: 0 rows on scratch, the moved measure when one is moved",
          green == 0 and bool(red) and all(r[0] == victim[0] for r in red),
          {"green_rows": green, "moved": [victim[0], victim[1], other], "red_rows": red[:5]})  # fmt: skip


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
        check("2a every activated measure has one dim_indicator row, none '_U'",
              counts[0] == prod_measures + 2 and counts[1] == counts[0] and counts[2] == 2 and counts[3] == 0
              and counts[4] == 0 and missing == 0,
              {"activated_measures_prod": prod_measures, "rows": counts[0], "distinct": counts[1],
               "special": counts[2], "null_subject": counts[3], "unassigned": counts[4],
               "missing": missing})  # fmt: skip
        old_cols = [r[0] for r in rows(con, "describe r2.gold.dim_indicator")]
        print("production dim_indicator columns:", old_cols, flush=True)
        same = [c for c in old_cols if c not in ("domain_key", "subject_area")]
        cols = ", ".join(f'"{c}"' for c in same)
        left = rows(con, f"select count(*) from (select {cols} from r2.gold.dim_indicator except all "
                         f"select {cols} from r2.{SCRATCH}.dim_indicator)")[0][0]  # fmt: skip
        right = rows(con, f"select count(*) from (select {cols} from r2.{SCRATCH}.dim_indicator except all "
                          f"select {cols} from r2.gold.dim_indicator)")[0][0]  # fmt: skip
        check("2a dim_indicator columns of production unchanged but domain_key, subject_area (EXCEPT ALL both ways)",
              left == 0 and right == 0, {"columns": len(same), "prod_only": left, "scratch_only": right})  # fmt: skip
        changed = rows(
            con,
            f"""select p.source_system, p.subject_area as prod_subject, count(*)
                from r2.gold.dim_indicator as p join r2.{SCRATCH}.dim_indicator as s using (measure_key)
                where p.domain_key is distinct from s.domain_key or p.subject_area is distinct from s.subject_area
                group by 1, 2 order by 1, 2""",
        )
        check("2a domain_key / subject_area change only on measures that are '_U' in production",
              all(r[1] == "_U" for r in changed), {"changed (source, prod subject, measures)": changed})  # fmt: skip
        notes["2a newly assigned curated measures (source, subject, measures)"] = rows(
            con,
            f"""select s.source_system, s.subject_area, count(*)
                from r2.gold.dim_indicator as p join r2.{SCRATCH}.dim_indicator as s using (measure_key)
                where p.subject_area = '_U' group by 1, 2 order by 1, 3 desc""",
        )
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
        notes["2b seeds (indicator_subject rows, sources)"] = rows(
            con,
            f"""select (select count(*) from r2.{SCRATCH}.indicator_subject),
                       (select count(distinct source_system) from r2.{SCRATCH}.indicator_subject)""",
        )[0]
        per_block(con)
        test_bites(con)
    except Exception as exc:
        traceback.print_exc()
        failures.append(f"trial stopped: {type(exc).__name__}: {str(exc)[:500]}")
    finally:
        if con is not None:
            con.close()
        (OUT / "p4b_trial.json").write_text(json.dumps(notes, indent=1, default=str))
        drop_scratch()
    print(json.dumps(notes, default=str), flush=True)
    short = {k: v["ok"] if isinstance(v, dict) and "ok" in v else "note" for k, v in notes.items()}
    annotate("notice", "p4b trial: checks", short)
    annotate("notice", "p4b trial: build", {k: notes[k] for k in notes if k.startswith(("1 ", "2a"))})
    annotate("notice", "p4b trial: curated", {k: notes[k] for k in notes if k.startswith("2b")})
    annotate("notice", "p4b trial: per-block coverage",
             {k: notes[k] for k in notes if k.startswith("2c per-block coverage") or k.startswith("2c per-block total")
              or k.startswith("2c per-block measures:")})  # fmt: skip
    annotate("notice", "p4b trial: per-block detail",
             {k: notes[k] for k in notes if k.startswith(("2c per-block MIPS", "2c per-block gus_dbw"))})  # fmt: skip
    annotate("notice", "p4b trial: test bites", {k: notes[k] for k in notes if k.startswith("2d")})
    annotate("error" if failures else "notice", "p4b trial: result", failures or "every check passed")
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
