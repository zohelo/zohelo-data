"""Dev trial (scratch only): GUS BDL cumulative periods and half-years (D45 for BDL; #2873 gold queue item 4).

1. Sample: every BDL subgroup with a variable whose first label main's rule gives frequency X (Dev probe 46813357368:
   48 subgroups), P2552 and P2798 (rejected in the first load), 10 random ordinary subgroups.
2. Two builder runs on the sample: A with main's labels, build and not-loaded SQL (dev/old_*.sql swapped in) into
   zz_dev_bdl_periods_a, B with this branch's SQL into zz_dev_bdl_periods_b.
3. Checks: every A observation, series and measure is in B unchanged (existing keys and values); B minus A only holds
   the new YTD and S measures; grain series_key x date_key, null keys, one frequency per measure in B; Silver = Gold +
   not loaded in both; rows by period kind and frequency; Poland spot values; the rejected blocks.

Reads production Silver and gold lookups; writes only to the two scratch namespaces and prefixes, which it removes.
At most 10 annotations. Deleted before merge.

python -m dev.bdl_periods_trial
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

SOURCE = "gus_bdl"
NS_A, NS_B = "zz_dev_bdl_periods_a", "zz_dev_bdl_periods_b"
ENTITY_DIR = Path("warehouse/entity")
SWAPPED = ("gold_gus_bdl_labels", "gold_gus_bdl_build", "gold_gus_bdl_not_loaded")
REJECTED = ["P2552", "P2798"]
X_FIRST = r"^([1-4]-[1-4] kwartał|.*półrocz|styczeń-)"
KIND = "case when measure_key like '%:YTD@%' then 'YTD' else '' end"


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def connect():
    con = duckdb.connect(os.path.join(os.environ.get("DUCKDB_TEMP_DIRECTORY", "/tmp"), "trial.duckdb"))
    con.execute("SET memory_limit = '8GB'; SET preserve_insertion_order = false; SET threads = 4")
    con.execute(f"SET temp_directory = '{os.environ.get('DUCKDB_TEMP_DIRECTORY', '/tmp')}'")
    con.execute("INSTALL httpfs; LOAD httpfs")
    endpoint = req("STORAGE_ENDPOINT_URL").replace("https://", "").rstrip("/")
    con.execute(
        "CREATE SECRET r2 (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, REGION 'auto', URL_STYLE 'path')",
        [req("STORAGE_WRITE_ACCESS_KEY"), req("STORAGE_WRITE_SECRET_KEY"), endpoint],
    )
    return con


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def candidates(cat) -> list[str]:
    var = cat.load_table(("silver", "bdl_variables")).scan(selected_fields=("subgroup_id", "n1")).to_arrow()
    con = duckdb.connect()
    con.register("v", var)
    return [
        r[0]
        for r in con.execute(
            f"select distinct subgroup_id from v where regexp_matches(lower(trim(n1)), '{X_FIRST}') order by 1"
        ).fetchall()
    ]


def run(namespace: str, blocks: list[str]) -> dict:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", namespace, "--minutes", "120", "--only", *blocks])
    keep = ("result", "todo", "built", "rows", "silver_rows", "rejected", "failed", "not_loaded", "minutes")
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
    for name in ("observations", "series", "measures"):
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
        ("o", "series_key, date_key", "value, observation_status_key, measure_key, geography_key, frequency, period_label"),
        ("s", "series_key", "measure_key, geography_key, unit_key, breakdown_json, sex_key, is_total, first_date, last_date, points"),
        ("m", "measure_key", "measure_name, measure_codes, unit_key, frequency, series, points"),
    ):
        a = f"(select {key}, {cols} from {short}_a where block_id in (select block_id from common))"
        b = f"(select {key}, {cols} from {short}_b where block_id in (select block_id from common))"
        out[short + " (A, B, A-B, B-A)"] = con.execute(
            f"select (select count(*) from {a}), (select count(*) from {b}), "
            f"(select count(*) from ({a} except all {b})), (select count(*) from ({b} except all {a}))"
        ).fetchone()
    out["o B-A by kind and frequency"] = con.execute(
        f"select {KIND} as kind, frequency, count(*) from (select b.* from o_b as b anti join o_a as a "
        "using (series_key, date_key) where b.block_id in (select block_id from common)) group by all order by 1, 2"
    ).fetchall()
    out["m B-A not YTD or S"] = con.execute(
        "select count(*) from m_b where block_id in (select block_id from common) "
        "and measure_key not in (select measure_key from m_a) "
        "and measure_key not like '%:YTD@%' and frequency <> 'S'"
    ).fetchone()[0]
    return out


def checks_b(con) -> dict:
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
        "by_kind (kind, freq, rows, measures, blocks, min, max)": con.execute(
            f"select {KIND} as kind, frequency, count(*), count(distinct measure_key), count(distinct block_id), "
            "min(date_key)::varchar, max(date_key)::varchar from o_b group by all order by 1, 2"
        ).fetchall(),
        "months (kind, freq, month, rows)": con.execute(
            f"select {KIND}, frequency, month(date_key), count(*) from o_b where frequency in ('S', 'Q', 'M') "
            "and (frequency = 'S' or measure_key like '%:YTD@%') group by all order by 1, 2, 3"
        ).fetchall(),
        "status": con.execute("select observation_status_key, count(*) from o_b group by 1 order by 2 desc").fetchall(),
        "zero_values_new": one(
            "select count(*) filter (where value = 0), count(*) from o_b where measure_key like '%:YTD@%' "
            "or frequency = 'S'"
        ),
    }


def poland(con) -> list:
    return con.execute(
        f"""with k as (
               select {KIND.replace("measure_key", "o.measure_key")} as kind, o.frequency, o.measure_key, m.measure_name, o.date_key, o.value, o.period_label
               from o_b as o join s_b as s using (series_key) join m_b as m on m.measure_key = o.measure_key
               where o.geography_key = 'PL' and s.is_total and (o.measure_key like '%:YTD@%' or o.frequency = 'S')
               qualify row_number() over (partition by o.series_key order by o.date_key desc) = 1)
           select kind, frequency, measure_key, left(measure_name, 100), date_key::varchar, value, period_label from k
           qualify row_number() over (partition by kind, frequency order by measure_key) <= 3 order by 1, 2, 3"""
    ).fetchall()


def zeros(con, cat, silver: dict, cands: list[str]) -> dict:
    """Exact zeros: share in A and B, and in Silver of the newly placed labels by channel, sign and text."""
    paths = sorted({p for b in cands for p in silver[b]["paths"]})
    con.execute(
        f"create or replace table sx as select subgroup_id, channel, attribute, value_text, value, "
        f"lower(trim(json_extract_string(dimension_values, '$[0]'))) as first_label from {files(paths)}"
    )
    con.execute(f"delete from sx where not regexp_matches(first_label, '{X_FIRST}')")
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    return {
        "A zeros, rows": q("select count(*) filter (where value = 0), count(*) from o_a")[0],
        "A zeros by freq": q("select frequency, count(*) filter (where value = 0), count(*) from o_a group by 1"),
        "new labels silver (channel, attribute, rows, with value, zeros)": q(
            "select channel, attribute, count(*), count(value), count(*) filter (where value = 0) from sx "
            "group by all order by 3 desc limit 12"
        ),
        "zero value_text": q("select value_text, count(*) from sx where value = 0 group by 1 order by 2 desc limit 5"),
        "zeros by subgroup (sub, zeros, with value)": q(
            "select subgroup_id, count(*) filter (where value = 0), count(value) from sx group by 1 "
            "order by 2 desc limit 12"
        ),
        "plain labels of the same subgroups, zeros (channel, attribute, zeros, with value)": q(
            f"select channel, attribute, count(*) filter (where value = 0), count(value) from "
            f"{files(paths)} where not regexp_matches(lower(trim(json_extract_string(dimension_values, '$[0]'))), "
            f"'{X_FIRST}') group by all order by 4 desc limit 8"
        ),
    }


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
        cands = [b for b in candidates(cat) if b in silver]
        rng = random.Random(2873)
        ordinary = sorted(b for b, v in silver.items() if b not in cands and b not in REJECTED and 1_000 <= v["rows"] <= 300_000)
        sample = sorted({*cands, *(b for b in REJECTED if b in silver), *rng.sample(ordinary, 10)})
        note(
            "bdl periods trial 1 sample",
            {
                "blocks_in_silver": len(silver),
                "candidates": len(cands),
                "candidate_silver_rows": sum(silver[b]["rows"] for b in cands),
                "sample_blocks": len(sample),
                "sample_silver_rows": sum(silver[b]["rows"] for b in sample),
                "random_ordinary": [b for b in sample if b not in cands and b not in REJECTED],
                "digest_new": obs.model_digest(SOURCE),
                "cleanup_before": before,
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
        con = connect()
        built_a, built_b = views(con, cat, NS_A, "a"), views(con, cat, NS_B, "b")
        note(
            "bdl periods trial 2 runs",
            {
                "digest_old": digest_old,
                "A_main": run_a,
                "B_branch": run_b,
                "B_again": {k: again_b[k] for k in ("result", "todo", "built", "rejected", "s")},
                "A_rejected": rej_a,
                "B_rejected": rej_b,
                "built_by_A_not_B": sorted(built_a - built_b)[:10],
                "built_by_B_not_A": sorted(built_b - built_a)[:10],
                "minutes": round((time.monotonic() - started) / 60, 1),
            },
        )
        note("bdl periods trial 3 A in B unchanged (A rows, B rows, A-B, B-A)", compare(con, sorted(built_a & built_b)))
        note("bdl periods trial 4 B checks", checks_b(con))
        note("bdl periods trial 5 Poland, newest value of new measures", poland(con))
        note(
            "bdl periods trial 6 new measures (sample)",
            con.execute(
                f"select measure_key, left(measure_name, 120), frequency, series, points from m_b "
                f"where measure_key like '%:YTD@%' or frequency = 'S' "
                f"qualify row_number() over (partition by {KIND}, frequency order by points desc) <= 3 order by 1"
            ).fetchall(),
        )
        note("bdl periods trial 8 exact zeros", zeros(con, cat, silver, cands))
        con.close()
    except Exception:
        note("bdl periods trial failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
    finally:
        for m, text in new_sql.items():
            (ENTITY_DIR / f"{m}.sql").write_text(text, encoding="utf-8")
        note("bdl periods trial 7 cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
