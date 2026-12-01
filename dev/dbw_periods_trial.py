"""Dev trial (scratch only): GUS DBW period kinds as their own measures (D45, Task #3547, gold queue item 1).

1. Candidates: every DBW block whose dictionary files name only periods the main rule leaves unplaced (Dev probe
   46735209549: 403 such blocks), from the id_okres rows of all dictionary files.
2. Two builder runs on the same sample (the candidates, the 9 curated blocks of #3289's spot check and 20 random
   ordinary blocks): A with main's period and build SQL (dev/old_*.sql swapped in) into zz_dev_dbw_periods_a, B with
   this branch's SQL into zz_dev_dbw_periods_b.
3. Checks: blocks rejected by A and built by B; grain series_key x date_key and null keys in B; Silver = Gold + not
   loaded in both runs; every block built by both runs has identical observations, series and measures (keys,
   values, statuses, names); measures by period kind; Poland spot values of the new measures; the newest curated
   gold.build_dbw values of the 9 blocks found in B.

Reads production Silver, Bronze dictionaries, gold.map_geography and gold.build_dbw; writes only to the two scratch
namespaces and prefixes, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.dbw_periods_trial
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time
import traceback

import duckdb

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from warehouse import observations as obs

SOURCE = "gus_dbw"
NS_A, NS_B = "zz_dev_dbw_periods_a", "zz_dev_dbw_periods_b"
ENTITY_DIR = Path("warehouse/entity")
SWAPPED = ("gold_gus_dbw_periods", "gold_gus_dbw_build")
CURATED9 = [
    "1038_16_105_4",
    "1038_16_92_4",
    "581_57_93_4",
    "1514_1360_95_3",
    "398_16_243_3",
    "875_143_95_1",
    "376_2_243_1",
    "305_1722_5_1",
    "469_16_117_1",
]
CHUNK = 400


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def connect():
    con = duckdb.connect()
    con.execute("SET memory_limit = '8GB'; SET preserve_insertion_order = false; SET threads = 8")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def candidates(con, silver: dict) -> tuple[list[str], dict]:
    """Blocks whose every period id is one main's rule does not place."""
    pairs = sorted({(b, p) for b, v in silver.items() for p in v.get("with", {}).get("dictionary", [])})
    paths = sorted({p for _, p in pairs})
    con.execute("create table d (entity_id varchar, element_id varchar, label varchar)")
    for i in range(0, len(paths), CHUNK):
        con.execute(
            f"insert into d select distinct entity_id, id_elementu, opis from {files(paths[i : i + CHUNK])} "
            "where lower(nazwa_kolumny) = 'id_okres'"
        )
    con.execute("create table labels as select distinct 'id_okres' as column_name, element_id, label from d")
    old = Path("dev/old_gold_gus_dbw_periods.sql").read_text(encoding="utf-8")
    con.execute(f"create table pe_old as {old}")
    new = (ENTITY_DIR / "gold_gus_dbw_periods.sql").read_text(encoding="utf-8")
    con.execute(f"create table pe_new as {new}")
    con.execute(
        "create table eb as select distinct d.entity_id, d.element_id, o.frequency as old_f, n.frequency as new_f, "
        "n.period_kind from d left join pe_old as o on cast(o.period_id as varchar) = d.element_id "
        "left join pe_new as n on cast(n.period_id as varchar) = d.element_id"
    )
    by_entity: dict[str, list] = {}
    for entity, has_old in con.execute("select entity_id, bool_or(old_f is not null) from eb group by 1").fetchall():
        by_entity[entity] = has_old
    per_block: dict[str, list[bool]] = {}
    for entity, has_old in by_entity.items():
        per_block.setdefault(obs.dbw_block(entity), []).append(has_old)
    found = [b for b, flags in per_block.items() if b in silver and not any(flags)]
    info = {
        "period_ids": con.execute("select count(*) from labels").fetchone()[0],
        "new_rule": con.execute(
            "select period_kind, frequency, count(*), min(period_id), max(period_id) from pe_new "
            "where period_kind is not null or frequency is null group by all order by 1, 2"
        ).fetchall(),
        "still_unplaced": con.execute(
            "select period_id, period_name from pe_new where frequency is null order by 1"
        ).fetchall(),
        "changed_plain": con.execute(
            "select count(*) from pe_old as o join pe_new as n using (period_id) where o.frequency is not null and "
            "(o.frequency <> n.frequency or o.first_month <> n.first_month or n.period_kind is not null)"
        ).fetchone()[0],
    }
    return sorted(found), info


def run(namespace: str, blocks: list[str]) -> dict:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", namespace, "--minutes", "200", "--only", *blocks])
    keep = ("result", "todo", "built", "rows", "silver_rows", "rejected", "failed", "not_loaded", "minutes", "bytes")
    brief = {k: out.get(k) for k in keep}
    brief["failed_blocks"] = out.get("failed_blocks")
    brief["s"] = round(time.monotonic() - started)
    nl = sum((out.get("not_loaded") or {}).values())
    brief["silver_eq_gold_plus_not_loaded"] = out.get("silver_rows") == (out.get("rows") or 0) + nl
    return brief


def rejected(cat, namespace: str) -> dict[str, str]:
    with contextlib.suppress(Exception):
        t = cat.load_table((namespace, obs.REJECTED[1]))
        if t.current_snapshot() is not None:
            data = t.scan(selected_fields=("entity", "error")).to_arrow().to_pylist()
            return {r["entity"].split(":", 1)[1]: (r["error"] or "")[:120] for r in data}
    return {}


def views(con, cat, namespace: str, tag: str) -> set[str]:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, namespace).items()}
    for name in ("observations", "series", "measures", "geography"):
        paths = [p for h in state[name].values() for p in h["paths"]]
        if paths:
            con.execute(f"create or replace table {name[0]}_{tag} as select * from {files(paths)}")
        else:
            con.execute(f"create or replace table {name[0]}_{tag} as select null::varchar as block_id where false")
    return set(state["observations"])


def compare(con, common: list[str]) -> dict:
    con.execute("create or replace table common as select unnest(?::varchar[]) as block_id", [common])
    out = {"blocks_built_by_both": len(common)}
    for short, key, cols in (
        (
            "o",
            "series_key, date_key",
            "value, observation_status_key, measure_key, geography_key, frequency, period_label",
        ),
        (
            "s",
            "series_key",
            "measure_key, geography_key, unit_key, breakdown_json, sex_key, is_total, first_date, last_date, points",
        ),
        ("m", "measure_key", "measure_name, measure_codes, unit_key, frequency, series, points"),
    ):
        a = f"(select {key}, {cols} from {short}_a where block_id in (select block_id from common))"
        b = f"(select {key}, {cols} from {short}_b where block_id in (select block_id from common))"
        out[short] = con.execute(
            f"select (select count(*) from {a}), (select count(*) from {b}), "
            f"(select count(*) from ({a} except all {b})), (select count(*) from ({b} except all {a}))"
        ).fetchone()
    return out


def checks_b(con, rescued: list[str]) -> dict:
    con.execute("create or replace table rescued as select unnest(?::varchar[]) as block_id", [rescued])
    one = lambda sql: con.execute(sql).fetchone()  # noqa: E731
    return {
        "rows_series_measures": one(
            "select (select count(*) from o_b), (select count(*) from s_b), (select count(*) from m_b)"
        ),
        "dup_series_x_date": one(
            "select count(*) from (select series_key, date_key from o_b group by all having count(*) > 1)"
        )[0],
        "null_keys": one(
            "select count(*) from o_b where series_key is null or measure_key is null or geography_key is null "
            "or date_key is null or frequency is null or value is null"
        )[0],
        "freq_per_measure_gt1": one(
            "select count(*) from (select measure_key from o_b group by 1 having count(distinct frequency) > 1)"
        )[0],
        "rescued_rows": one("select count(*) from o_b where block_id in (select block_id from rescued)")[0],
        "by_kind": con.execute(
            "select coalesce(regexp_extract(measure_key, ':(YTD|3Y|Y[0-9]{2})@', 1), '') as kind, frequency, "
            "count(*), count(distinct measure_key), count(distinct block_id), min(date_key)::varchar, "
            "max(date_key)::varchar from o_b group by all order by 1, 2"
        ).fetchall(),
        "kind_outside_rescued": one(
            "select count(*) from o_b where regexp_matches(measure_key, ':(YTD|3Y|Y[0-9]{2})@') "
            "and block_id not in (select block_id from rescued)"
        )[0],
        "date_months_ytd": con.execute(
            "select frequency, month(date_key), count(*) from o_b where measure_key like '%:YTD@%' group by all "
            "order by 1, 2"
        ).fetchall(),
        "status": con.execute("select observation_status_key, count(*) from o_b group by 1 order by 2 desc").fetchall(),
        "geo_x_share": one(
            "select round(100.0 * count(*) filter (where geography_key = '_X') / count(*), 1) from o_b "
            "where block_id in (select block_id from rescued)"
        )[0],
    }


def poland(con) -> list:
    """Newest Poland value of the new measures: two of each kind, the largest blocks first."""
    return con.execute(
        """with k as (
               select o.measure_key, m.measure_name, o.date_key, o.value, o.period_label,
                      regexp_extract(o.measure_key, ':(YTD|3Y|Y[0-9]{2})@', 1) as kind
               from o_b as o join s_b as s using (series_key) join m_b as m on m.measure_key = o.measure_key
               where o.geography_key = 'PL' and s.is_total and regexp_matches(o.measure_key, ':(YTD|3Y|Y[0-9]{2})@')
               qualify row_number() over (partition by o.series_key order by o.date_key desc) = 1)
           select kind, measure_key, left(measure_name, 90), date_key::varchar, value, period_label from k
           qualify row_number() over (partition by kind order by measure_key) <= 2 order by 1, 2"""
    ).fetchall()


def curated(con, cat) -> list:
    table = cat.load_table(("gold", "build_dbw"))
    cur = table.scan(selected_fields=("block_id", "geography_key", "date_key", "value")).to_arrow()
    con.register("cur_all", cur)
    listed = ", ".join(f"'{b}'" for b in CURATED9)
    return con.execute(
        f"""with c as (select * from cur_all where block_id in ({listed}) and date_key is not null
                       qualify date_key = max(date_key) over (partition by block_id))
            select c.block_id, max(c.date_key)::varchar, count(*),
                   count(*) filter (where exists (select 1 from o_b as o where o.block_id = c.block_id
                       and o.geography_key = c.geography_key and o.date_key = c.date_key
                       and abs(o.value - c.value) < 1e-9)),
                   max(c.value) filter (where c.geography_key = 'PL')
            from c group by 1 order by 1"""
    ).fetchall()


def cleanup(cat, client) -> dict:
    out = {}
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    for ns in (NS_A, NS_B):
        gone = {"tables": 0, "objects": 0}
        for _ in range(3):
            listed = [t[1] for t in cat.list_tables(ns)] if (ns,) in cat.list_namespaces() else []
            if not listed:
                break
            for name in listed:
                with contextlib.suppress(Exception):
                    cat.drop_table((ns, name))
                    gone["tables"] += 1
            time.sleep(5)
        with contextlib.suppress(Exception):
            cat.drop_namespace(ns)
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/"):
            keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if keys:
                client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
                gone["objects"] += len(keys)
        gone["objects_left"] = sum(
            len(p.get("Contents", []))
            for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=ns + "/")
        )
        gone["namespace_left"] = (ns,) in cat.list_namespaces()
        out[ns] = gone
    out["production_gus_dbw_tables"] = sorted(t[1] for t in cat.list_tables("gold") if t[1].startswith("gus_dbw_"))
    return out


def main() -> None:
    tmp = "/mnt/duckdb_tmp"
    try:
        subprocess.run(["sudo", "mkdir", "-p", tmp], check=True)
        subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=True)
    except Exception:
        tmp = tempfile.mkdtemp(prefix="duckdb_tmp")
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp
    cat, client = catalog(), s3()
    before = cleanup(cat, client)
    obs.annotate = lambda *a, **k: None  # the trial writes its own compact annotations
    new_sql = {m: (ENTITY_DIR / f"{m}.sql").read_text(encoding="utf-8") for m in SWAPPED}
    try:
        started = time.monotonic()
        silver = obs.silver_blocks(cat, SOURCE)
        con = connect()
        cands, info = candidates(con, silver)
        rng = random.Random(3547)
        ordinary = sorted(
            b for b, v in silver.items() if b not in cands and b not in CURATED9 and 1_000 <= v["rows"] <= 500_000
        )
        sample = sorted({*cands, *(b for b in CURATED9 if b in silver), *rng.sample(ordinary, 20)})
        note(
            "dbw periods trial 1 rule and sample",
            {
                **info,
                "blocks_in_silver": len(silver),
                "candidates": len(cands),
                "candidate_silver_rows": sum(silver[b]["rows"] for b in cands),
                "sample_blocks": len(sample),
                "sample_silver_rows": sum(silver[b]["rows"] for b in sample),
                "random_ordinary": [b for b in sample if b not in cands and b not in CURATED9],
                "digest_new": obs.model_digest(SOURCE),
                "cleanup_before": {k: v for k, v in before.items() if k != "production_gus_dbw_tables"},
                "minutes": round((time.monotonic() - started) / 60, 1),
            },
        )
        for m in SWAPPED:
            (ENTITY_DIR / f"{m}.sql").write_text(Path(f"dev/old_{m}.sql").read_text(encoding="utf-8"), encoding="utf-8")
        try:
            digest_old = obs.model_digest(SOURCE)
            run_a = run(NS_A, sample)
        finally:
            for m, text in new_sql.items():
                (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        run_b = run(NS_B, sample)
        again_b = run(NS_B, sample)
        rej_a, rej_b = rejected(cat, NS_A), rejected(cat, NS_B)
        built_a, built_b = views(con, cat, NS_A, "a"), views(con, cat, NS_B, "b")
        rescued = sorted(b for b in rej_a if b in built_b)
        note(
            "dbw periods trial 2 runs",
            {
                "digest_old": digest_old,
                "A_main": run_a,
                "B_branch": run_b,
                "B_again": {k: again_b[k] for k in ("todo", "built", "rejected", "s")},
                "A_rejected": len(rej_a),
                "A_rejected_not_candidates": sorted(set(rej_a) - set(cands))[:10],
                "candidates_not_rejected_by_A": sorted(set(cands) - set(rej_a))[:10],
                "A_reject_reasons": sorted({v[:60] for v in rej_a.values()})[:5],
                "B_built_of_A_rejected": len(rescued),
                "B_rejected": rej_b,
                "built_by_A_not_by_B": sorted(built_a - built_b)[:10],
            },
        )
        note(
            "dbw periods trial 3 existing blocks unchanged (A rows, B rows, A-B, B-A)",
            compare(con, sorted(built_a & built_b)),
        )
        note("dbw periods trial 4 B checks", checks_b(con, rescued))
        note("dbw periods trial 5 Poland, newest value of new measures", poland(con))
        note(
            "dbw periods trial 6 curated 9 (block, newest date, curated rows, found in B, PL value)", curated(con, cat)
        )
        note(
            "dbw periods trial 7 B measures of the new kinds (sample)",
            con.execute(
                "select measure_key, left(measure_name, 110), frequency, series, points from m_b "
                "where regexp_matches(measure_key, ':(YTD|3Y|Y[0-9]{2})@') "
                "qualify row_number() over (partition by regexp_extract(measure_key, ':(YTD|3Y|Y[0-9]{2})@', 1), "
                "frequency order by points desc) <= 2 order by 1"
            ).fetchall(),
        )
        con.close()
    except Exception:
        note("dbw periods trial failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
    finally:
        for m, text in new_sql.items():
            (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        note("dbw periods trial 8 cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
