"""P4 PR 5 Dev trial (#3681, deliverable #3665): the curated feed (warehouse/facts.py) against production inputs, into
the scratch namespace zz_dev_p4facts only; dropped at the end, also on failure. Deleted before merge.

Reads production gold_stage.build_* and gold.dim_indicator (and, for the comparison, gold.fact_annual … fact_daily,
gold.dim_series, gold.dim_geography) read-only; writes only zz_dev_p4facts.* and the prefix zz_dev_p4facts/.

1. facts.run --trial zz_dev_p4facts (every registered block), then a second run (must find every block current).
2. Per block: the (series_key, date_key) set of curated:<model> in the scratch subject facts against gold_block =
   <model> in the five old facts (count, distinct, xor and sum of the key hash; the same over key + value + status);
   for blocks that differ, the exact differences both ways by frequency, with samples.
3. Keys: breakdown_sk against gold.dim_series per series_key; geography_sk against gold.dim_geography.

python -m dev.p4f_trial [--only <model> ...] [--keep]
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from ingestion.common.r2 import catalog, req, s3

NS = "zz_dev_p4facts"
OLD = ("fact_annual", "fact_semiannual", "fact_quarterly", "fact_monthly", "fact_daily")
HASH = "cast(cast(cast('0x' || substr(md5({}), 1, 16) as ubigint) as bit) as bigint)"


def note(title: str, data, level: str = "notice") -> None:
    text = json.dumps(data, separators=(",", ":"), default=str)
    print(text, flush=True)
    for i in range(0, max(len(text), 1), 3800):
        print(f"::{level} title={title}{'' if i == 0 else f' ({i // 3800 + 1})'}::{text[i : i + 3800]}", flush=True)


def drop(cat, client) -> dict:
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    out = {"tables": 0, "errors": [], "objects": 0}
    for attempt in range(8):
        listed = list(cat.list_tables(NS)) if (NS,) in cat.list_namespaces() else []
        if not listed:
            break
        for t in listed:
            try:
                cat.drop_table(t)
                out["tables"] += 1
            except Exception as exc:
                out["errors"].append(f"{'.'.join(t)}: {type(exc).__name__}: {str(exc)[:120]}")
            time.sleep(0.5)
        time.sleep(5 * (attempt + 1))
    for _ in range(6):
        try:
            if (NS,) in cat.list_namespaces():
                cat.drop_namespace(NS)
        except Exception as exc:
            out["errors"].append(f"namespace: {type(exc).__name__}: {str(exc)[:120]}")
        if (NS,) not in cat.list_namespaces():
            break
        time.sleep(10)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            out["objects"] += len(keys)
    out["namespace_left"] = (NS,) in cat.list_namespaces()
    out["errors"] = out["errors"][:5]
    return out


def compare(only: list[str] | None) -> dict:
    from ops import gold_keys

    con = gold_keys.connect()
    con.execute("SET memory_limit = '11GB'")
    con.execute(f"SET temp_directory = '{os.environ['DUCKDB_TEMP_DIRECTORY']}'")
    new_tables = [
        r[0]
        for r in con.execute(
            "select table_name from information_schema.tables where table_catalog = 'r2' and table_schema = ? "
            "and table_name like 'fact\\_%' escape '\\'",
            [NS],
        ).fetchall()
    ]
    cols = "gold_block, series_key, date_key, frequency, value, observation_status_key"
    old_union = " union all ".join(f"select {cols} from r2.gold.{t}" for t in OLD)
    new_union = " union all ".join(
        f"select substr(gold_block, 9) as gold_block, series_key, date_key, frequency, value, observation_status_key, "
        f"breakdown_sk, geography_sk, geography_key, '{t}' as fact from r2.{NS}.{t} where gold_block like 'curated:%'"
        for t in new_tables
    ) or (
        "select null::varchar as gold_block, null::varchar as series_key, null::date as date_key, null::varchar as "
        "frequency, null::double as value, null::varchar as observation_status_key, null::bigint as breakdown_sk, "
        "null::bigint as geography_sk, null::varchar as geography_key, null::varchar as fact where false"
    )
    filt = ""
    if only:
        filt = "where gold_block in (" + ", ".join("'" + m.replace("'", "") + "'" for m in only) + ")"
    t0 = time.time()
    con.execute(f"create temp table old as select * from ({old_union}) {filt}")
    con.execute(f"create temp table new as select * from ({new_union}) {filt}")
    loaded = round(time.time() - t0)
    key = "series_key || '|' || cast(date_key as varchar)"
    payload = (
        f"{key} || '|' || frequency || '|' || coalesce(cast(value as varchar), 'null') || '|' || "
        "coalesce(observation_status_key, 'null')"
    )
    fp = f"""
        select gold_block, count(*) as n, count(distinct {key}) as k, bit_xor({HASH.format(key)}) as x,
            sum(cast({HASH.format(key)} as hugeint)) as s, bit_xor({HASH.format(payload)}) as px,
            sum(cast({HASH.format(payload)} as hugeint)) as ps
        from {{}} group by 1
    """
    old_fp = {r[0]: r[1:] for r in con.execute(fp.format("old")).fetchall()}
    new_fp = {r[0]: r[1:] for r in con.execute(fp.format("new")).fetchall()}
    blocks = sorted(set(old_fp) | set(new_fp))
    same_keys = [b for b in blocks if b in old_fp and b in new_fp and old_fp[b][:4] == new_fp[b][:4]]
    same_all = [b for b in same_keys if old_fp[b][4:] == new_fp[b][4:]]
    differ = [b for b in blocks if b not in same_keys]
    detail = {}
    for b in differ[:25]:
        missing = con.execute(
            "select frequency, count(*), min(series_key || ' @ ' || cast(date_key as varchar)) from ("
            "select series_key, date_key, frequency from old where gold_block = ? except "
            "select series_key, date_key, frequency from new where gold_block = ?) group by 1",
            [b, b],
        ).fetchall()
        extra = con.execute(
            "select frequency, count(*), min(series_key || ' @ ' || cast(date_key as varchar)) from ("
            "select series_key, date_key, frequency from new where gold_block = ? except "
            "select series_key, date_key, frequency from old where gold_block = ?) group by 1",
            [b, b],
        ).fetchall()
        detail[b] = {
            "old_rows": old_fp.get(b, [0])[0],
            "new_rows": new_fp.get(b, [0])[0],
            "only_old": [list(r) for r in missing],
            "only_new": [list(r) for r in extra],
        }
    payload_differ = {}
    for b in [b for b in same_keys if b not in same_all][:10]:
        payload_differ[b] = con.execute(
            "select count(*), min(o.series_key || ' @ ' || cast(o.date_key as varchar) || ': ' || "
            "coalesce(cast(o.value as varchar), 'null') || ' vs ' || coalesce(cast(n.value as varchar), 'null')) "
            "from old as o join new as n using (gold_block, series_key, date_key) where o.gold_block = ? and ("
            "o.value is distinct from n.value or o.observation_status_key is distinct from n.observation_status_key "
            "or o.frequency is distinct from n.frequency)",
            [b],
        ).fetchone()
    breakdown = con.execute(
        "select count(*) filter (where d.series_key is null), count(*) filter (where d.breakdown_sk <> n.breakdown_sk),"
        " count(*) from (select distinct series_key, breakdown_sk from new) as n "
        "left join r2.gold.dim_series as d using (series_key)"
    ).fetchone()
    geography = con.execute(
        "select count(*) filter (where g.geography_key is null), "
        "count(*) filter (where g.geography_sk <> n.geography_sk), count(*) "
        "from (select distinct geography_key, geography_sk from new where geography_key <> '_X') as n "
        "left join r2.gold.dim_geography as g using (geography_key)"
    ).fetchone()
    by_fact = {r[0]: r[1] for r in con.execute("select fact, count(*) from new group by 1 order by 1").fetchall()}
    totals = {
        "old_rows": con.execute("select count(*) from old").fetchone()[0],
        "new_rows": con.execute("select count(*) from new").fetchone()[0],
        "old_by_frequency": dict(con.execute("select frequency, count(*) from old group by 1").fetchall()),
        "new_by_frequency": dict(con.execute("select frequency, count(*) from new group by 1").fetchall()),
    }
    con.close()
    return {
        "load_seconds": loaded,
        "blocks_old": len(old_fp),
        "blocks_new": len(new_fp),
        "blocks_same_keys": len(same_keys),
        "blocks_same_keys_and_values": len(same_all),
        "blocks_differ": len(differ),
        "differ": differ[:40],
        "detail": detail,
        "payload_differ": {k: list(v) for k, v in payload_differ.items()},
        "breakdown_sk_vs_dim_series": dict(
            zip(("series_not_in_dim_series", "differ", "series"), breakdown, strict=True)
        ),
        "geography_sk_vs_dim_geography": dict(zip(("keys_not_in_dim", "differ", "keys"), geography, strict=True)),
        "new_rows_by_fact": by_fact,
        **totals,
    }


def main(argv: list[str]) -> int:
    only = None
    if "--only" in argv:
        only = [a for a in argv[argv.index("--only") + 1 :] if not a.startswith("--")]
    keep = "--keep" in argv
    tmp = "/mnt/duckdb_tmp"
    subprocess.run(["sudo", "mkdir", "-p", tmp], check=False)
    subprocess.run(["sudo", "chown", str(os.getuid()), tmp], check=False)
    os.environ["DUCKDB_TEMP_DIRECTORY"] = tmp if Path(tmp).is_dir() and os.access(tmp, os.W_OK) else "/tmp/duckdb_tmp"
    cat, client = catalog(), s3()
    note("p4f leftover drop", drop(cat, client))
    status = 1
    try:
        from warehouse import facts

        args = ["--trial", NS, "--minutes", "200", "--workers", "3"] + (["--only", *only] if only else [])
        t0 = time.time()
        first = facts.run(args)
        note("p4f run 1", {k: first[k] for k in first if k not in ("rows_by_fact",)})
        note("p4f run 1 rows by fact", first["rows_by_fact"])
        second = facts.run(args)
        note(
            "p4f run 2 (idempotent)",
            {k: second[k] for k in ("result", "complete_before", "todo", "built", "removed", "emptied", "minutes")},
        )
        result = compare(only)
        note("p4f compare", result, "notice" if result["blocks_differ"] == 0 else "warning")
        status = 0 if first["result"] == "complete" and second["todo"] == 0 else 1
        note("p4f timing", {"minutes_total": round((time.time() - t0) / 60, 1)})
    except Exception as exc:
        import traceback

        note(
            "p4f crashed",
            {"error": f"{type(exc).__name__}: {exc}"[:1500], "tb": traceback.format_exc()[-2000:]},
            "error",
        )
        status = 1
    finally:
        if not keep:
            note("p4f drop", drop(cat, client))
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
