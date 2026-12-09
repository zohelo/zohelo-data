"""Dev trial of Gold redesign P3 PR 3 (#3659): the dbt cut-over to the source combination dimension.
Run 3: the declared breakdown dataset (un_sdg: measure_key), deterministic dim_series, measure_dimensions time from
dim_measure (#3649 comment 7567085471). Adds: slot distribution per source (datasets at 7, 8, over 8), two consecutive
full builds of dim_series compared in every column, measure_dimensions compared except the time rows of measures in
two frequencies (listed), un_sdg per-block definition with dataset_key = measure_key and the un_sdg sex/age
differences from the block-wide definition.

1. `dbt build --target prod` of poc_dim_series, poc_dim_breakdown, _slot, _member, poc_measure_dimensions and
   kpi_dimension with their tests, with the dbt var gold_schema = zz_dev_p3c (only that scratch namespace is written)
   and `--defer --state` a manifest parsed with the production namespaces, so every unselected model and seed
   (gold_stage build stages and maps, gold.dim_geography, dim_measure, bridge_kpi_measure, seeds) is read from
   production. Left out: the fact relationship tests and kpi_value_range / kpi_geography_unmatched (they read the
   production facts; the key fingerprint covers series_key) and dim_breakdown_slots (run read-only below: a known
   failure is reported, not fatal to the build).
2. The singular tests' compiled SQL read-only, and an incremental run of the four per-block models
   (changed_blocks = nbp, un_sdg), fingerprinted before and after.
3. Comparisons, read-only (ops.gold_keys.connect(), R2 READ_ONLY):
   a. ops/gold_keys fingerprints of dim_series, production vs scratch (zero differences wanted), and every other
      column of dim_series;
   b. measure_dimensions and kpi_dimension, production vs scratch, EXCEPT ALL both ways;
   c. per-block definition: warehouse/entity/gold_breakdown_combinations.sql per dataset over production
      dim_series (its breakdown text) vs the scratch dim_breakdown (breakdown_sk, sex_key, age_key per series);
   d. kpi.rows(): origin/main's kpi.py (dev/kpi_main.py) on production inputs vs this branch's kpi.py on the same
      facts with the scratch dim_series, dim_breakdown and dim_breakdown_slot, for every defined KPI;
   e. published content built from both (nothing written): v1 kpi_series and kpi_latest per published KPI, v2
      gold_rows, kpi_cells and series_json per v2 KPI.
4. The scratch namespace is dropped (writable attach of the scratch namespace only).
Exit 1 when a check fails. Deleted before the merge.
"""

from __future__ import annotations

from collections import Counter
import importlib.util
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

SCRATCH = "zz_dev_p3c"
STATE = Path("/tmp/p3c_state")
WAITING = [
    f"poc_build_{b}"
    for b in (
        "cez_open_data", "epo_statistics", "gus_nsp2021", "gus_psr2020", "internet_gov_broadband", "nid_monuments",
        "osm_poland", "senat",
    )
]  # fmt: skip
BASE_VARS = {"topics": TOPICS, "waiting_blocks": WAITING}
VARS = {**BASE_VARS, "gold_schema": SCRATCH}
MODELS = [
    "poc_dim_series", "poc_dim_breakdown", "poc_dim_breakdown_slot", "poc_dim_breakdown_member",
    "poc_measure_dimensions", "kpi_dimension",
]  # fmt: skip
PER_BLOCK = MODELS[:4]
EXCLUDE = [
    "kpi_value_range", "kpi_geography_unmatched",
    *(f"relationships_poc_fact_{f}_series_key__series_key__ref_poc_dim_series_"
      for f in ("annual", "semiannual", "quarterly", "monthly", "daily")),
    # production dim_measure has not caught up with six blocks built since 21:00 (cez_open_data, epo_statistics,
    # gus_nsp2021, gus_psr2020, internet_gov_broadband, osm_poland): checked read-only below, by block
    "relationships_poc_dim_series_measure_key__measure_key__ref_poc_dim_measure_",
    "relationships_poc_measure_dimensions_measure_key__measure_key__ref_poc_dim_measure_",
    "relationships_kpi_dimension_measure_key__measure_key__ref_poc_dim_measure_",
]  # fmt: skip
PROD_MEASURES = "(select distinct measure_key from r2.gold.dim_series)"
SINGULAR = [
    "dim_series_breakdown_grain", "dim_breakdown_orphans", "dim_breakdown_slots", "dim_breakdown_dataset_key",
    "dim_series_measure_frequencies", "dim_breakdown_slot_orphans", "breakdown_text_repeated_dimension",
]  # fmt: skip
WARN_ONLY = {"dim_series_measure_frequencies"}
COMPILED = WAREHOUSE / "target" / "compiled" / "zohelo"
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
        r["unique_id"].split(".")[-1] if r["unique_id"].startswith("model.") else r["unique_id"].split(".", 2)[-1]: {
            "status": r["status"],
            "seconds": round(r.get("execution_time") or 0),
            "failures": r.get("failures"),
            "message": (r.get("message") or "")[:300],
        }
        for r in data
    }


def build_with_retry(*args: str, variables: dict | None = None) -> tuple[int, dict]:
    code = dbt(*args, variables=variables)
    found = results()
    for attempt in range(2):
        transient = [
            n for n, r in found.items() if r["status"] == "error" and any(
                w in r["message"] for w in ("429", "Too Many", "timed out", "Connection", "503"))
        ]  # fmt: skip
        if code == 0 or not transient:
            break
        print(f"transient errors {transient}; dbt retry {attempt + 1}", flush=True)
        time.sleep(90)
        code = subprocess.run(
            ["dbt", "retry", "--target", "prod", "--project-dir", str(WAREHOUSE), "--profiles-dir", str(WAREHOUSE)],
            cwd=WAREHOUSE, check=False,
        ).returncode  # fmt: skip
        found.update(results())
    return code, found


def rows(con, sql: str, params=None) -> list[tuple]:
    return con.execute(sql, params or []).fetchall()


def check(name: str, ok: bool, detail) -> None:
    notes[name] = {"ok": ok, "detail": detail}
    print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str)[:3000], flush=True)
    if not ok:
        failures.append(name)


def fingerprint_scratch(con) -> dict:
    found = gold_keys.fingerprint(con, SCRATCH, tables={"dim_series": "series_key"})
    found["breakdown"] = rows(
        con,
        f"""select count(*), count(distinct breakdown_sk), bit_xor(breakdown_sk),
                   (select count(*) from r2.{SCRATCH}.dim_breakdown_slot),
                   (select count(*) from r2.{SCRATCH}.dim_breakdown_member),
                   (select bit_xor(member_sk) from r2.{SCRATCH}.dim_breakdown_member),
                   (select bit_xor(hash(dataset_key, slot, dimension_id, promoted_to, codes))
                    from r2.{SCRATCH}.dim_breakdown_slot),
                   bit_xor(hash(breakdown_sk, slot_1_code, slot_2_code, slot_3_code, slot_4_code, slot_5_code,
                                slot_6_code, slot_7_code, slot_8_code, slot_1_label, sex_key, age_key, is_total))
            from r2.{SCRATCH}.dim_breakdown""",
    )[0]
    found["series_sk"] = rows(con, f"select bit_xor(hash(series_key, breakdown_sk)) from r2.{SCRATCH}.dim_series")[0]
    return found


def compare_tables(con, name: str, key_cols: str, prod: str, scratch: str) -> None:
    left = rows(con, f"select count(*) from (select * from {prod} except all select * from {scratch})")[0][0]
    right = rows(con, f"select count(*) from (select * from {scratch} except all select * from {prod})")[0][0]
    counts = rows(con, f"select (select count(*) from {prod}), (select count(*) from {scratch})")[0]
    sample = []
    if left or right:
        sample = rows(
            con,
            f"""(select 'prod only' as side, {key_cols} from (select * from {prod} except all select * from {scratch})
                 limit 8)
                union all
                (select 'scratch only', {key_cols} from (select * from {scratch} except all select * from {prod})
                 limit 8)""",
        )
    check(name, left == 0 and right == 0, {"rows": counts, "prod_only": left, "scratch_only": right,
                                           "sample": sample})  # fmt: skip


def per_block_definition(con) -> None:
    """3c: the per-block SQL per dataset over production dim_series vs the scratch keys."""
    import duckdb

    sql = (WAREHOUSE / "entity" / "gold_breakdown_combinations.sql").read_text(encoding="utf-8")
    prod = con.execute(
        """select source_system, block_id, measure_key, breakdown_json, breakdown_label_json, is_total, series_key
           from r2.gold.dim_series"""
    ).to_arrow_table()
    maps = con.execute(
        """select 'sex' as promoted_to, source_system, source_dimension, source_code, sex_key as k, match_type
           from r2.gold_stage.map_sex
           union all select 'age', source_system, source_dimension, source_code, age_key, match_type
           from r2.gold_stage.map_age"""
    ).to_arrow_table()
    new = con.execute(
        f"""select s.series_key, s.breakdown_sk, b.sex_key, b.age_key from r2.{SCRATCH}.dim_series as s
            left join r2.{SCRATCH}.dim_breakdown as b using (breakdown_sk)"""
    ).to_arrow_table()
    local = duckdb.connect()
    local.register("prod", prod)
    local.register("maps", maps)
    local.register("new", new)
    local.execute("create table qualifier (dimension_id varchar, code varchar, promoted_to varchar, match_type varchar)")
    datasets = local.execute(
        """select distinct source_system, block_id, case when source_system = 'un_sdg' then measure_key end
           from prod order by all"""
    ).fetchall()
    datasets += [("un_sdg", b, "block-wide") for (b,) in local.execute(
        "select distinct block_id from prod where source_system = 'un_sdg'").fetchall()]  # fmt: skip
    local.execute(
        "create table expected (series_key varchar, breakdown_sk bigint, sex_key varchar, age_key varchar, "
        "dataset_key varchar)"
    )
    local.execute("create table expected_block as select * from expected where false")
    errors = []
    for source, block, part in datasets:
        scoped = source == "gus_bdl"  # warehouse/observations.py SOURCES map_scope: block
        target = "expected_block" if part == "block-wide" else "expected"
        if part and part != "block-wide":  # the declared dataset: block_id read as the rest of the measure_key
            local.execute(
                "create or replace temp table build as select * replace (substr(measure_key, length(source_system) "
                "+ 2) as block_id) from prod where source_system = ? and block_id = ? and measure_key = ?",
                [source, block, part],
            )
        else:
            local.execute("create or replace temp table build as select * from prod where source_system = ? and "
                          "block_id = ?", [source, block])  # fmt: skip
        dimension = "split_part(source_dimension, ':', 2)" if scoped else "source_dimension"
        scope = (
            "split_part(source_dimension, ':', 1)" if scoped else "cast(null as varchar)"
        )
        local.execute(
            f"""create or replace temp table promotion as select promoted_to, {scope} as map_block,
                {dimension} as dimension_id, source_code as code, k as conformed_key, match_type
                from maps where source_system = ? and (not ? or source_dimension like '%:%')""",
            [source, scoped],
        )
        try:
            local.execute(
                f"""insert into {target} select b.series_key, x.breakdown_sk, x.sex_key, x.age_key, x.dataset_key
                    from ({sql}) as x inner join build as b using (breakdown_json)"""
            )
        except Exception as exc:  # report and go on
            errors.append(f"{source}:{block}:{part}: {type(exc).__name__}: {str(exc)[:200]}")
    diff = local.execute(
        """select count(*), count(*) filter (where n.series_key is null),
                  count(*) filter (where n.breakdown_sk is distinct from e.breakdown_sk),
                  count(*) filter (where n.sex_key is distinct from e.sex_key),
                  count(*) filter (where n.age_key is distinct from e.age_key)
           from expected as e left join new as n using (series_key)"""
    ).fetchall()[0]
    sample = local.execute(
        """select e.dataset_key, e.series_key, e.breakdown_sk, n.breakdown_sk, e.sex_key, n.sex_key, e.age_key,
                  n.age_key
           from expected as e left join new as n using (series_key)
           where n.breakdown_sk is distinct from e.breakdown_sk or n.sex_key is distinct from e.sex_key
              or n.age_key is distinct from e.age_key
           limit 10"""
    ).fetchall()
    total = local.execute("select count(*) from prod").fetchall()[0][0]
    by_source = local.execute(
        """select split_part(e.dataset_key, ':', 1) as source, count(*),
                  count(*) filter (where n.breakdown_sk is distinct from e.breakdown_sk),
                  count(*) filter (where e.dataset_key like 'un\\_sdg:%:%:%' escape '\\')
           from expected as e left join new as n using (series_key) group by 1 order by 1"""
    ).fetchall()
    check(
        "3c per-block definition vs dbt (breakdown_sk, sex_key, age_key per series; un_sdg dataset_key = measure_key)",
        not errors and diff[0] == total and not any(diff[1:]),
        {"datasets": len(datasets), "series_prod": total, "compared": diff[0], "missing_in_scratch": diff[1],
         "sk_diff": diff[2], "sex_diff": diff[3], "age_diff": diff[4], "errors": errors[:5], "sample": sample,
         "un_sdg_rows": [r for r in by_source if r[0] == "un_sdg"]},
    )  # fmt: skip
    # un_sdg: the measure-level keys against the block-wide definition (one dataset for the whole block)
    shift = local.execute(
        """select 'sex' as dim, b.sex_key as block_wide, n.sex_key as per_measure, count(*) as series
           from expected_block as b join new as n using (series_key) where b.sex_key is distinct from n.sex_key
           group by all
           union all
           select 'age', b.age_key, n.age_key, count(*) from expected_block as b join new as n using (series_key)
           where b.age_key is distinct from n.age_key group by all order by all"""
    ).fetchall()
    shared = local.execute(
        """with k as (select p.breakdown_json, p.measure_key, n.sex_key, n.age_key from prod as p
                      join new as n using (series_key) where p.source_system = 'un_sdg')
           select count(*) filter (where measures > 1),
                  count(*) filter (where measures > 1 and (sexes > 1 or ages > 1)),
                  list(breakdown_json || ' sex ' || sex_list || ' age ' || age_list)
                      filter (where sexes > 1 or ages > 1)[1:6]
           from (select breakdown_json, count(distinct measure_key) as measures, count(distinct sex_key) as sexes,
                        count(distinct age_key) as ages, string_agg(distinct sex_key, '/') as sex_list,
                        string_agg(distinct age_key, '/') as age_list
                 from k group by 1)"""
    ).fetchall()[0]
    notes["3c un_sdg sex/age: per measure vs block-wide"] = {
        "series_compared": local.execute("select count(*) from expected_block").fetchall()[0][0],
        "differences (dim, block-wide, per-measure, series)": shift,
        "breakdown texts in several measures": shared[0],
        "of which with differing sex/age keys across measures": shared[1],
        "examples": shared[2],
    }  # fmt: skip
    print("3c un_sdg", json.dumps(notes["3c un_sdg sex/age: per measure vs block-wide"], default=str), flush=True)


def load_old_kpi():
    from warehouse import kpi as new

    spec = importlib.util.spec_from_file_location("kpi_main", ROOT / "dev" / "kpi_main.py")
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    old.PROJECT = new.PROJECT
    return old, new


def kpi_and_published() -> None:
    """3d and 3e."""
    from ingestion.common.r2 import catalog
    from warehouse import publish, publish_v2
    from warehouse.publish import read_tables, seed

    old, new = load_old_kpi()
    cat = catalog()
    concepts = new.defined()
    read_a = old.read(cat, "gold", concepts)
    if read_a["inputs"] is None:
        check("3d kpi inputs read", False, {k: v for k, v in read_a.items() if k != "inputs"})
        return
    inputs_a = read_a["inputs"]
    keys = new.measure_keys(inputs_a[new.BRIDGE], concepts)
    scans = new.input_scans(SCRATCH, keys)
    wanted = [(SCRATCH, t) for t in ("dim_series", "dim_breakdown", "dim_breakdown_slot")]
    read_b, missing, _ = read_tables(cat, wanted, set(), waits=(), scans={k: scans[k] for k in wanted})
    if missing:
        check("3d kpi inputs read", False, {"missing": missing})
        return
    inputs_b = {k: v for k, v in inputs_a.items() if k != "dim_series"}
    inputs_b.update({name: t for (_ns, name), t in read_b.items()})
    check("3d orphans (new inputs)", new.orphans(inputs_b) == 0, {"orphans": new.orphans(inputs_b),
                                                                  "old_orphans": read_a["orphans"]})  # fmt: skip
    rows_a = old.rows(inputs_a, concepts)
    rows_b = new.rows(inputs_b, concepts)
    stats = Counter()
    first: list = []
    by_concept: dict[str, dict] = {}
    for concept in sorted(concepts):
        a, b = rows_a[concept], rows_b[concept]
        stats["rows_a"] += a.num_rows
        stats["rows_b"] += b.num_rows
        if a.schema != b.schema:
            stats["schema_diff"] += 1
            first.append((concept, "schema", str(a.schema)[:200], str(b.schema)[:200]))
        other = [c for c in a.column_names if c != "breakdown_json"]
        if a.num_rows != b.num_rows or a.select(other).to_pylist() != b.select(other).to_pylist():
            stats["concepts_other_columns_diff"] += 1
            first.append((concept, "other columns", a.num_rows, b.num_rows))
            continue
        ta, tb = a.column("breakdown_json").to_pylist(), b.column("breakdown_json").to_pylist()
        sources = a.column("source_system").to_pylist()
        parsed_diff = sum(json.loads(x) != json.loads(y) for x, y in zip(ta, tb, strict=True))
        stats["parsed_diff_not_un_sdg"] += sum(
            json.loads(x) != json.loads(y) for x, y, s in zip(ta, tb, sources, strict=True) if s != "un_sdg"
        )
        order_diff = sum(list(json.loads(x)) != list(json.loads(y)) for x, y in zip(ta, tb, strict=True))
        stats["text_equal"] += sum(x == y for x, y in zip(ta, tb, strict=True))
        stats["parsed_diff"] += parsed_diff
        stats["key_order_diff"] += order_diff
        if parsed_diff:
            sample = next((x, y) for x, y in zip(ta, tb, strict=True) if json.loads(x) != json.loads(y))
            by_concept[concept] = {"rows": a.num_rows, "parsed_diff": parsed_diff, "sample": sample}
    check(
        "3d kpi.rows() today vs branch without un_sdg (every column; breakdown_json parsed)",
        not stats["schema_diff"] and not stats["concepts_other_columns_diff"] and not stats["parsed_diff_not_un_sdg"],
        {k: stats[k] for k in ("rows_a", "rows_b", "parsed_diff_not_un_sdg", "schema_diff",
                               "concepts_other_columns_diff")},
    )  # fmt: skip
    check(
        "3d kpi.rows() today vs branch (every column; breakdown_json parsed)",
        not stats["schema_diff"] and not stats["concepts_other_columns_diff"] and not stats["parsed_diff"],
        {"concepts": len(concepts), **stats, "first": first[:5], "parsed_diff_by_concept": dict(list(by_concept.items())[:8])},
    )  # fmt: skip

    # 3e published content
    measures = seed("kpi_measure")
    licensed = publish.licensed_sources(seed("source"), seed("licence"))
    checked_at = {"x": "2026-12-09T00:00:00Z"}
    generated_at = "2026-12-09T00:00:00Z"
    v1 = Counter()
    v1_diff = []
    for kpi in seed("kpi"):
        if kpi["status"] != "published" or kpi["kpi_key"] not in concepts:
            continue
        docs = []
        for table in (rows_a[kpi["kpi_key"]], rows_b[kpi["kpi_key"]]):
            metrics = publish.v1_rows(publish.licence_gated(table, licensed, kpi["kpi_key"]))
            series = publish.kpi_series(metrics, measures, kpi["kpi_key"], kpi["unit_key"])
            try:
                latest = publish.kpi_latest(metrics, measures, checked_at, kpi["kpi_key"], kpi["unit_key"],
                                            generated_at)  # fmt: skip
            except Exception as exc:  # the same failure on both sides is no difference
                latest = f"{type(exc).__name__}: {exc}"[:200]
            docs.append((series.to_pylist(), series.schema, latest))
        v1["kpis"] += 1
        if docs[0] != docs[1]:
            v1["differ"] += 1
            v1_diff.append(kpi["kpi_key"])
    check("3e v1 series.parquet and latest.json content", not v1["differ"], {**v1, "differ_kpis": v1_diff[:20]})
    geo_rows = seed("geography_v2")
    geo = publish_v2.geography_map(geo_rows)
    geo_order = {g["geography_key"]: int(g["sort"]) for g in geo_rows}
    aliases = {(a["source_system"], a["source_dimension"]): a["dimension_key"] for a in seed("dimension_alias")}
    member_rows = seed("kpi_member")
    v2 = Counter()
    v2_diff = []
    for entry in publish_v2.v2_kpis(seed("kpi"), seed("kpi_v2_map")):
        if entry["concept"] not in concepts:
            continue
        curated: dict[str, set[str]] = {}
        for m in member_rows:
            if m["v2_key"] == entry["kpi_key"]:
                curated.setdefault(m["dimension_key"], set()).add(m["member_key"])
        docs = []
        for table in (rows_a[entry["concept"]], rows_b[entry["concept"]]):
            gold = publish_v2.gold_rows(table, entry, geo)
            cells, dims = publish_v2.kpi_cells(gold, curated, aliases)
            doc, problems = publish_v2.series_json(entry, cells, measures, geo_order)
            index = publish_v2.gold_index(gold, aliases)
            index = {str(k): sorted(json.dumps(v, sort_keys=True, default=str) for v in vs) for k, vs in index.items()}
            docs.append((json.dumps(doc, sort_keys=True, default=str), dims, problems, index))
        v2["kpis"] += 1
        if docs[0] != docs[1]:
            v2["differ"] += 1
            v2_diff.append(entry["kpi_key"])
    check("3e v2 series.json content, dimensions and read-back index", not v2["differ"],
          {**v2, "differ_kpis": v2_diff[:20]})  # fmt: skip


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = None
    try:
        # 0. production manifest for --defer (the production namespaces of every unselected node)
        code = dbt("parse", variables=BASE_VARS, defer=False)
        STATE.mkdir(parents=True, exist_ok=True)
        shutil.copy(WAREHOUSE / "target" / "manifest.json", STATE / "manifest.json")
        con = gold_keys.connect()
        notes["prechecks"] = {
            "scratch_tables_before": rows(con, f"select count(*) from information_schema.tables where table_catalog = "
                                                f"'r2' and table_schema = '{SCRATCH}'")[0][0],
            "gold_build_gleif": rows(con, "select count(*) from information_schema.tables where table_catalog = 'r2' "
                                          "and table_schema = 'gold' and table_name like 'build\\_%' escape '\\'")[0][0],
            "gold_stage_snapshot_blocks": rows(con, "select table_name from information_schema.tables where "
                                                    "table_catalog = 'r2' and table_schema = 'gold_stage' and "
                                                    "table_name in ('build_gleif', 'build_mf_biala_lista')"),
        }  # fmt: skip
        con.close()
        con = None

        # 1. build into scratch
        code, found = build_with_retry("build", "--select", *MODELS, *SINGULAR, "--exclude", *EXCLUDE)
        timing = {n: (r["status"], r["seconds"]) for n, r in found.items() if n in MODELS}
        bad = {
            n: r for n, r in found.items()
            if r["status"] not in ("success", "pass") and not (n in WARN_ONLY and r["status"] == "warn")
        }  # fmt: skip
        check("1 dbt build into scratch (models and tests)", code == 0 and not bad,
              {"exit": code, "nodes": len(found), "models": timing, "not_passed": bad})  # fmt: skip

        # 2. singular tests read-only, incremental run
        dbt("compile", "--select", *SINGULAR)
        con = gold_keys.connect()
        for test in SINGULAR:
            sql = (COMPILED / "tests" / f"{test}.sql").read_text(encoding="utf-8")
            found_rows = rows(con, sql)
            if test == "dim_breakdown_slots":
                check("2 dim_breakdown_slots: datasets over eight slots", not found_rows,
                      [(r[0], r[1], r[2][:12]) for r in found_rows[:5]])  # fmt: skip
            elif test in WARN_ONLY:
                notes[f"2 warning test {test} (measures whose series stand in two frequency facts)"] = {
                    "measures": len(found_rows), "rows": found_rows[:40]}
            else:
                check(f"2 test {test}", not found_rows, found_rows[:5])
        notes["2 slots per dataset by source (datasets at 7, at 8, over 8, max, datasets)"] = rows(
            con,
            f"""select source_system, count(*) filter (where slots = 7), count(*) filter (where slots = 8),
                       count(*) filter (where slots > 8), max(slots), count(*)
                from (select source_system, dataset_key, max(slot) as slots from r2.{SCRATCH}.dim_breakdown_slot
                      group by all)
                group by 1 order by 1""",
        )
        over = sum(r[3] for r in notes["2 slots per dataset by source (datasets at 7, at 8, over 8, max, datasets)"])
        check("2 datasets over eight slots (dim_breakdown_slot)", over == 0, {"over_8": over})
        # two consecutive full builds of dim_series, every column
        import duckdb

        first_build = con.execute(f"select * from r2.{SCRATCH}.dim_series").to_arrow_table()
        con.close()
        con = None
        code = dbt("run", "--select", "poc_dim_series")
        con = gold_keys.connect()
        second_build = con.execute(f"select * from r2.{SCRATCH}.dim_series").to_arrow_table()
        local = duckdb.connect()
        local.register("b1", first_build)
        local.register("b2", second_build)
        one = local.execute("select count(*) from (select * from b1 except all select * from b2)").fetchall()[0][0]
        two = local.execute("select count(*) from (select * from b2 except all select * from b1)").fetchall()[0][0]
        check("2 two consecutive full builds of dim_series identical in every column",
              code == 0 and one == 0 and two == 0 and first_build.num_rows == second_build.num_rows,
              {"exit": code, "rows": [first_build.num_rows, second_build.num_rows], "first_only": one,
               "second_only": two, "columns": first_build.column_names})  # fmt: skip
        local.close()
        before = fingerprint_scratch(con)
        con.close()
        con = None
        incremental_vars = {**VARS, "changed_blocks": ["poc_build_nbp", "poc_build_un_sdg"]}
        code, found = build_with_retry("run", "--select", *PER_BLOCK, variables=incremental_vars)
        con = gold_keys.connect()
        after = fingerprint_scratch(con)
        same = json.dumps(before["tables"], sort_keys=True) == json.dumps(after["tables"], sort_keys=True)
        check("2 incremental run (nbp, un_sdg replaced) leaves every key as it was",
              code == 0 and same and before["breakdown"] == after["breakdown"]
              and before["series_sk"] == after["series_sk"],
              {"exit": code, "breakdown_before": before["breakdown"], "breakdown_after": after["breakdown"],
               "models": {n: r["status"] for n, r in found.items()}})  # fmt: skip

        # 3a keys, over the blocks production dim_series holds (six blocks built since are not in it yet)
        prod_blocks = [r[0] for r in rows(con, "select distinct gold_block from r2.gold.dim_series order by 1")]
        new_blocks = rows(
            con,
            f"""select gold_block, count(*), count(*) filter (where measure_key not in
                       (select measure_key from r2.gold.dim_measure))
                from r2.{SCRATCH}.dim_series where gold_block not in (select gold_block from r2.gold.dim_series)
                group by 1 order by 1""",
        )
        notes["3a blocks in scratch not yet in production dim_series (block, series, without prod dim_measure row)"] = (
            new_blocks)
        orphans = rows(
            con,
            f"""select 'dim_series', gold_block, count(*) from r2.{SCRATCH}.dim_series
                where measure_key not in (select measure_key from r2.gold.dim_measure)
                  and gold_block in (select gold_block from r2.gold.dim_series) group by all
                union all
                select 'measure_dimensions', null, count(*) from r2.{SCRATCH}.measure_dimensions
                where measure_key not in (select measure_key from r2.gold.dim_measure)
                  and measure_key in {PROD_MEASURES}
                union all
                select 'kpi_dimension', null, count(*) from r2.{SCRATCH}.kpi_dimension
                where measure_key not in (select measure_key from r2.gold.dim_measure)
                  and measure_key in {PROD_MEASURES}""",
        )
        check("3a measure_key relationships to production dim_measure (blocks in production dim_series)",
              not any(r[2] for r in orphans), orphans)  # fmt: skip
        prod = gold_keys.fingerprint(con, "gold", blocks=prod_blocks, tables={"dim_series": "series_key"})
        scratch_fp = gold_keys.fingerprint(con, SCRATCH, blocks=prod_blocks, tables={"dim_series": "series_key"})
        diffs = gold_keys.compare(prod, scratch_fp)
        check("3a gold_keys dim_series: production vs scratch (production's blocks)", not diffs,
              {"differences": diffs[:20], "blocks": len(prod_blocks),
               "total": scratch_fp["tables"]["dim_series"]["total"]})  # fmt: skip
        columns = ("series_key, measure_key, geography_key, source_system, block_id, unit_key, sex_key, "
                   "is_total, first_date, last_date, points, gold_block")  # fmt: skip
        compare_tables(con, "3a dim_series other columns (all but frequency, geography_source_code)",
                       "series_key, gold_block", f"(select {columns} from r2.gold.dim_series)",
                       f"(select {columns} from r2.{SCRATCH}.dim_series where gold_block in "
                       f"(select gold_block from r2.gold.dim_series))")  # fmt: skip
        notes["3a frequency changes (prod, scratch, series)"] = rows(
            con, f"""select p.frequency, s.frequency, count(*) from r2.gold.dim_series as p
                     join r2.{SCRATCH}.dim_series as s using (series_key)
                     where p.frequency is distinct from s.frequency group by all order by all""")  # fmt: skip
        notes["3a geography_source_code changes (source, scratch is smaller, series)"] = rows(
            con, f"""select p.source_system, s.geography_source_code < p.geography_source_code, count(*)
                     from r2.gold.dim_series as p join r2.{SCRATCH}.dim_series as s using (series_key)
                     where p.geography_source_code is distinct from s.geography_source_code
                     group by all order by all""")  # fmt: skip
        columns += ", frequency, geography_source_code"
        names = [c.strip() for c in columns.split(",")]
        per_column = rows(
            con,
            "select " + ", ".join(f"count(*) filter (where p.{c} is distinct from s.{c})" for c in names)
            + ", list(distinct p.source_system) filter (where "
            + " or ".join(f"p.{c} is distinct from s.{c}" for c in names) + ")"
            + f" from r2.gold.dim_series as p join r2.{SCRATCH}.dim_series as s using (series_key)",
        )[0]
        notes["3a dim_series columns that differ (prod vs scratch, by series_key)"] = {
            **{c: n for c, n in zip(names, per_column[:-1], strict=True) if n}, "sources": per_column[-1]}
        example = rows(
            con,
            f"""select p.series_key, p.geography_source_code, s.geography_source_code, p.points, s.points,
                       p.last_date, s.last_date, p.is_total, s.is_total, p.sex_key, s.sex_key
                from r2.gold.dim_series as p join r2.{SCRATCH}.dim_series as s using (series_key)
                where p.geography_source_code is distinct from s.geography_source_code or p.points <> s.points
                   or p.last_date <> s.last_date or p.is_total <> s.is_total or p.sex_key <> s.sex_key limit 3""",
        )
        notes["3a dim_series columns that differ (prod vs scratch, by series_key)"]["example"] = example
        # 3b catalogue
        two_freq = (
            f"(select measure_key from r2.gold.dim_measure where len(frequencies) > 1 and measure_key in "
            f"(select measure_key from r2.{SCRATCH}.dim_series))"
        )
        notes["3b measures in two or more frequencies (dim_measure, with series)"] = rows(
            con, f"select measure_key, frequencies from r2.gold.dim_measure where measure_key in {two_freq} "
                 f"order by 1")  # fmt: skip
        not_time2 = f"where not (dimension = 'time' and measure_key in {two_freq}) and measure_key in {PROD_MEASURES}"
        compare_tables(con, "3b measure_dimensions except the time rows of measures in two frequencies",
                       "measure_key, dimension, members",
                       f"(select * from r2.gold.measure_dimensions {not_time2})",
                       f"(select * from r2.{SCRATCH}.measure_dimensions {not_time2})")  # fmt: skip
        notes["3b measure_dimensions time rows of measures in two frequencies (side, measure, members)"] = rows(
            con,
            f"""select 'prod' as side, measure_key, members, member_count from r2.gold.measure_dimensions
                where dimension = 'time' and measure_key in {two_freq}
                union all
                select 'scratch', measure_key, members, member_count from r2.{SCRATCH}.measure_dimensions
                where dimension = 'time' and measure_key in {two_freq} order by 2, 1""",
        )
        compare_tables(con, "3b measure_dimensions (all rows of production's measures)",
                       "measure_key, dimension, members", "r2.gold.measure_dimensions",
                       f"(select * from r2.{SCRATCH}.measure_dimensions where measure_key in {PROD_MEASURES})")  # fmt: skip
        sdg = rows(con, f"select count(*) from r2.{SCRATCH}.measure_dimensions where measure_key like 'un\\_sdg:%' "
                        f"escape '\\'")[0][0]  # fmt: skip
        check("3b measure_dimensions un_sdg rows = 2107", sdg == 2107, {"scratch": sdg})
        notes["3b kpi_dimension women_in_parliament rows (prod, scratch)"] = rows(
            con, f"""select 'prod', * from r2.gold.kpi_dimension where kpi_key like '%women\\_in\\_parliament%'
                     escape '\\' union all select 'scratch', * from r2.{SCRATCH}.kpi_dimension
                     where kpi_key like '%women\\_in\\_parliament%' escape '\\' order by all""")  # fmt: skip
        compare_tables(con, "3b kpi_dimension (production's measures)", "kpi_key, dimension_key, measure_key, members",
                       "r2.gold.kpi_dimension",
                       f"(select * from r2.{SCRATCH}.kpi_dimension where measure_key in {PROD_MEASURES})")  # fmt: skip
        notes["3b un_sdg rows of measure_dimensions (prod, scratch)"] = rows(
            con, f"select (select count(*) from r2.gold.measure_dimensions where measure_key like 'un\\_sdg:%' escape "
                 f"'\\'), (select count(*) from r2.{SCRATCH}.measure_dimensions where measure_key like 'un\\_sdg:%' "
                 f"escape '\\')")[0]  # fmt: skip
        # shape of the new tables
        notes["dim_breakdown"] = {
            "rows": rows(con, f"select count(*), count(distinct dataset_key), count(distinct source_system) "
                              f"from r2.{SCRATCH}.dim_breakdown")[0],
            "by_source_top": rows(con, f"select source_system, count(*) from r2.{SCRATCH}.dim_breakdown group by 1 "
                                       f"order by 2 desc limit 12"),
            "sex": rows(con, f"select sex_key, count(*) from r2.{SCRATCH}.dim_breakdown group by 1 order by 2 desc"),
            "age_special": rows(con, f"select age_key, count(*) from r2.{SCRATCH}.dim_breakdown where age_key like "
                                     f"'\\_%' escape '\\' group by 1 order by 2 desc"),
            "age_exact": rows(con, f"select count(*) from r2.{SCRATCH}.dim_breakdown where age_key not like "
                                   f"'\\_%' escape '\\'")[0][0],
            "member_match": rows(con, f"select promoted_to, match_type, count(*) from "
                                      f"r2.{SCRATCH}.dim_breakdown_member where promoted_to is not null "
                                      f"group by all order by all"),
            "slot_rows": rows(con, f"select count(*), max(slot) from r2.{SCRATCH}.dim_breakdown_slot")[0],
            "member_rows": rows(con, f"select count(*) from r2.{SCRATCH}.dim_breakdown_member")[0][0],
            "un_sdg_keys_per_measure": rows(con, """select max(n), count(*) filter (where n > 8) from (
                select measure_key, count(distinct k) as n from (select measure_key,
                unnest(json_keys(breakdown_json)) as k from r2.gold.dim_series where source_system = 'un_sdg')
                group by 1)"""),
        }  # fmt: skip
        print("dim_breakdown", json.dumps(notes["dim_breakdown"], default=str), flush=True)
        per_block_definition(con)
        con.close()
        con = None
        kpi_and_published()
    except Exception as exc:
        traceback.print_exc()
        failures.append(f"trial stopped: {type(exc).__name__}: {str(exc)[:500]}")
    finally:
        if con is not None:
            con.close()
        (OUT / "p3c_trial.json").write_text(json.dumps(notes, indent=1, default=str))
        drop_scratch()
    short = {k: v["ok"] if isinstance(v, dict) and "ok" in v else v for k, v in notes.items()}
    annotate("notice", "p3c trial: checks", short)
    annotate("notice", "p3c trial: build and keys", {k: notes[k] for k in notes if k.startswith(("1 ", "2 ", "3a"))})
    annotate("notice", "p3c trial: catalogue and per-block", {k: notes[k] for k in notes if k.startswith(("3b", "3c"))})
    annotate("notice", "p3c trial: kpi and published", {k: notes[k] for k in notes if k.startswith(("3d", "3e"))})
    annotate("notice", "p3c trial: dim_breakdown shape", notes.get("dim_breakdown"))
    annotate("error" if failures else "notice", "p3c trial: result", failures or "every check passed")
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
    annotate("warning" if left else "notice", "p3c trial: scratch dropped", {"dropped": dropped, "left": left})


if __name__ == "__main__":
    sys.exit(main())
