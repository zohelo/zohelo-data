"""Dev trial (scratch only): GUS DBW areas without a code (D46, gold queue item 2, open decision 6).

1. The new gus_dbw rows of gold.map_geography: the macro poc_geography__gus_dbw (warehouse/macros/sources/gus_dbw.sql)
   rendered with Jinja and run over production gold.dim_geography and the branch's seed dbw_area, then the shared
   map's last step (an area not in dim_geography is _X). Compared with production's gus_dbw rows: every name mapped
   today keeps its key.
2. Sample: the smallest blocks whose territory lists powiaty (the ten shared names included), blocks with both
   Wałbrzych ids, 15 random blocks with a territory but no powiat, and the 9 curated blocks.
3. Two builder runs on the sample: A with main's areas step (dev/old_gold_gus_dbw_areas.sql) and production's map
   into zz_dev_dbw_areas_a; B with the branch's step and the new map into zz_dev_dbw_areas_b (the lookup file is
   replaced after the export), then B again (idempotent).
4. Checks: no block rejected by B that A built (D29); grain series_key x date_key and null keys in B; Silver = Gold +
   not loaded; every A row with a key other than _X is in B unchanged (key, date, value); rows moved from _X to a
   powiat; powiaty reached; the seeded ids; additivity: powiaty summed to their voivodeship where the block holds
   both (by measure, breakdown and date), for every voivodeship and for the six that hold a shared name.

Reads production Silver, Bronze dictionaries, gold.map_geography and gold.dim_geography; writes only to the two
scratch namespaces and prefixes, which it removes. At most 10 annotations. Deleted before merge.

python -m dev.dbw_areas_trial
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
import jinja2
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from warehouse import observations as obs

SOURCE = "gus_dbw"
NS_A, NS_B = "zz_dev_dbw_areas_a", "zz_dev_dbw_areas_b"
STEP = Path("warehouse/entity/gold_gus_dbw_areas.sql")
CURATED9 = [
    "1038_16_105_4", "1038_16_92_4", "581_57_93_4", "1514_1360_95_3", "398_16_243_3",
    "875_143_95_1", "376_2_243_1", "305_1722_5_1", "469_16_117_1",
]
CHUNK = 300
WOJ = (
    "'POLSKA','DOLNOŚLĄSKIE','KUJAWSKO-POMORSKIE','LUBELSKIE','LUBUSKIE','ŁÓDZKIE','MAŁOPOLSKIE','MAZOWIECKIE',"
    "'OPOLSKIE','PODKARPACKIE','PODLASKIE','POMORSKIE','ŚLĄSKIE','ŚWIĘTOKRZYSKIE','WARMIŃSKO-MAZURSKIE',"
    "'WIELKOPOLSKIE','ZACHODNIOPOMORSKIE'"
)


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


def new_map(con, cat) -> dict:
    """The branch's gus_dbw map rows, from the macro itself, over production dim_geography and the branch's seed."""
    geo = cat.load_table(("gold", "dim_geography")).scan().to_arrow()
    con.register("geo_all", geo)
    con.execute("create table geo as select * from geo_all")
    con.execute(
        "create table dbw_area as select * from read_csv('warehouse/seeds/dbw_area.csv', header = true, "
        "columns = {'position_id': 'BIGINT', 'name': 'VARCHAR', 'geography_key': 'VARCHAR', 'evidence': 'VARCHAR', "
        "'checked_on': 'DATE'})"
    )
    env = jinja2.Environment()
    env.globals["ref"] = lambda name: name
    module = env.from_string(Path("warehouse/macros/sources/gus_dbw.sql").read_text(encoding="utf-8")).module
    ctes = str(module.poc_geography__gus_dbw())
    con.execute(
        f"create table nm as with {ctes} select m.source_code, coalesce(g.geography_key, '_X') as geography_key "
        "from gus_dbw as m left join geo as g on m.geography_key = g.geography_key and g.geography_key <> '_X'"
    )
    old = cat.load_table(("gold", "map_geography")).scan(selected_fields=("source_system", "source_code", "geography_key"))
    old = old.to_arrow()
    con.register("om_all", old.filter(pc.equal(old.column("source_system"), SOURCE)))
    con.execute("create table om as select distinct source_code, geography_key from om_all")
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    return {
        "new_rows": q("select count(*), count(distinct source_code), count(*) filter (where geography_key <> '_X') from nm")[0],
        "new_by_kind": q(
            "select case when source_code like '% #%' then 'seed' else split_part(source_code, ' ', 1) end, "
            "geography_key = '_X', count(*) from nm group by all order by 1, 2"
        ),
        "old_mapped": q("select count(*) from om where geography_key <> '_X'")[0][0],
        "old_mapped_changed": q(
            "select o.source_code, o.geography_key, n.geography_key from om as o left join nm as n using (source_code) "
            "where o.geography_key <> '_X' and n.geography_key is distinct from o.geography_key"
        ),
        "old_unmapped_now_mapped": q(
            "select count(*) from om as o join nm as n using (source_code) where o.geography_key = '_X' "
            "and n.geography_key <> '_X'"
        )[0][0],
        "x_names": q("select source_code from nm where geography_key = '_X' and source_code not like '% #%' order by 1"),
        "powiat_keys": q("select count(distinct geography_key) from nm where geography_key like 'TERC:____'")[0][0],
    }


def sample(con, silver: dict) -> tuple[list[str], dict]:
    pairs = sorted({p for v in silver.values() for p in v.get("with", {}).get("dictionary", [])})
    con.execute("create table d (entity_id varchar, slot integer, position_id bigint, name varchar)")
    for i in range(0, len(pairs), CHUNK):
        con.execute(
            f"insert into d select distinct entity_id, cast(right(lower(nazwa_kolumny), 1) as integer), "
            f"try_cast(id_elementu as bigint), upper(trim(opis)) from {files(pairs[i : i + CHUNK])} "
            "where regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$')"
        )
    con.execute(
        "create macro blk(e) as regexp_replace(regexp_replace(e, '^([0-9]+_[0-9]+_[0-9]+)_[0-9]{4}(_[0-9]{1,3})_pl$', "
        "'\\1\\2_pl'), '(_[0-9]{4})?_pl$', '')"
    )
    con.execute(
        "create table bp as select blk(entity_id) as block_id, bool_or(name like 'POWIAT %') as powiat, "
        "bool_or(name in (select name from dbw_area)) as shared, "
        "count(distinct position_id) filter (where name = 'POWIAT M. WAŁBRZYCH') as walbrzych, "
        f"bool_or(name in ({WOJ}) or regexp_matches(name, '^(MAKROREGION|REGION|PODREGION) ')) as area "
        "from d group by 1"
    )
    rows = {b: v["rows"] for b, v in silver.items()}
    info = con.execute("select block_id, powiat, shared, walbrzych, area from bp").fetchall()
    shared = sorted((rows[b], b) for b, _, s, _, _ in info if s and b in rows)
    walb = sorted((rows[b], b) for b, _, _, w, _ in info if w > 1 and b in rows)
    plain = sorted(b for b, p, _, _, a in info if a and not p and b in rows and 1_000 <= rows[b] <= 300_000)
    rng = random.Random(46)
    picked = {b for _, b in shared[:25]} | {b for _, b in walb[:3]} | set(rng.sample(plain, min(15, len(plain))))
    picked |= {b for b in CURATED9 if b in rows}
    out = sorted(picked)
    return out, {
        "blocks_with_powiat": sum(1 for _, p, _, _, _ in info if p),
        "blocks_with_shared_name": len(shared),
        "blocks_with_two_walbrzych_ids": len(walb),
        "sample": len(out),
        "sample_rows": sum(rows[b] for b in out),
        "shared_sample_rows": [r for r, _ in shared[:25]][-1:] if shared else [],
    }


def run(namespace: str, blocks: list[str]) -> dict:
    started = time.monotonic()
    out = obs.run(["--source", SOURCE, "--trial", namespace, "--minutes", "200", "--only", *blocks])
    keep = ("result", "todo", "built", "rows", "silver_rows", "rejected", "failed", "not_loaded", "minutes")
    brief = {k: out.get(k) for k in keep}
    brief["s"] = round(time.monotonic() - started)
    nl = sum((out.get("not_loaded") or {}).values())
    brief["silver_eq_gold_plus_not_loaded"] = out.get("silver_rows") == (out.get("rows") or 0) + nl
    return brief


def rejected(cat, namespace: str) -> dict[str, str]:
    with contextlib.suppress(Exception):
        t = cat.load_table((namespace, obs.REJECTED[1]))
        if t.current_snapshot() is not None:
            data = t.scan(selected_fields=("entity", "error")).to_arrow().to_pylist()
            return {r["entity"].split(":", 1)[1]: (r["error"] or "")[:160] for r in data}
    return {}


def views(con, cat, namespace: str, tag: str) -> set[str]:
    state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids(SOURCE, namespace).items()}
    for name in ("observations", "series", "geography"):
        paths = [p for h in state[name].values() for p in h["paths"]]
        if paths:
            con.execute(f"create or replace table {name[0]}_{tag} as select * from {files(paths)}")
        else:
            con.execute(f"create or replace table {name[0]}_{tag} as select null::varchar as block_id where false")
    return set(state["observations"])


def checks(con, common: list[str]) -> dict:
    con.execute("create or replace table common as select unnest(?::varchar[]) as block_id", [common])
    one = lambda sql: con.execute(sql).fetchone()  # noqa: E731
    keyed_a = "(select block_id, geography_key, date_key, value, measure_key from o_a where geography_key <> '_X' and block_id in (select block_id from common))"
    keyed_b = "(select block_id, geography_key, date_key, value, measure_key from o_b where block_id in (select block_id from common))"
    return {
        "rows_a_b": one("select (select count(*) from o_a), (select count(*) from o_b)"),
        "dup_series_x_date_b": one(
            "select count(*) from (select series_key, date_key from o_b group by all having count(*) > 1)"
        )[0],
        "null_keys_b": one(
            "select count(*) from o_b where series_key is null or measure_key is null or geography_key is null "
            "or date_key is null or frequency is null or value is null"
        )[0],
        "a_keyed_rows_missing_in_b": one(f"select count(*) from ({keyed_a} except all {keyed_b})")[0],
        "x_rows_a_b": one(
            "select count(*) filter (where geography_key = '_X') from o_a where block_id in (select block_id from common)"
        )[0],
        "x_rows_b": one(
            "select count(*) filter (where geography_key = '_X') from o_b where block_id in (select block_id from common)"
        )[0],
        "b_by_level": con.execute(
            "select case when geography_key like 'TERC:____' then 'powiat' when geography_key like 'TERC:__' "
            "then 'woj' else geography_key end as k, count(*), count(distinct geography_key) from o_b "
            "where geography_key in ('_X', '_Z', 'PL') or geography_key like 'TERC:%' group by 1 order by 2 desc"
        ).fetchall(),
        "powiaty_reached_b": one("select count(distinct geography_key) from o_b where geography_key like 'TERC:____'")[0],
        "x_names_left_b_top": con.execute(
            "select split_part(geography_source_code, ' #', 1), count(*) from g_b where geography_key = '_X' "
            "group by 1 order by 2 desc limit 25"
        ).fetchall(),
        "rows_of_one_code_two_keys_b": one(
            "select count(*) from (select block_id, geography_source_code from g_b group by all "
            "having count(distinct geography_key) > 1)"
        )[0],
        "seeded_ids_b": con.execute(
            "select a.position_id, a.geography_key, count(distinct g.block_id), "
            "count(distinct g.geography_key) filter (where g.geography_key <> a.geography_key) from dbw_area as a "
            "left join g_b as g on g.geography_source_code = upper(a.name) || ' #' || a.position_id group by 1, 2 "
            "order by 1"
        ).fetchall(),
    }


def additivity(con) -> dict:
    """Powiaty summed to their voivodeship, where a B block holds both for one measure, breakdown and date."""
    con.execute(
        """create or replace table add_b as
        with o as (
            select o.block_id, o.measure_key, s.breakdown_json, o.date_key, o.geography_key, o.value
            from o_b as o join s_b as s using (series_key)),
        p as (
            select o.block_id, o.measure_key, o.breakdown_json, o.date_key, g.parent_key as woj, sum(o.value) as v,
                   count(*) as n
            from o join geo as g on g.geography_key = o.geography_key and g.level_name = 'powiat' group by all)
        select p.*, w.value as wv, (select count(*) from geo as x where x.parent_key = p.woj and x.level_name = 'powiat')
               as all_n
        from p join o as w on w.block_id = p.block_id and w.measure_key = p.measure_key
            and w.breakdown_json is not distinct from p.breakdown_json and w.date_key = p.date_key
            and w.geography_key = p.woj"""
    )
    shared = "('TERC:02','TERC:06','TERC:08','TERC:10','TERC:12','TERC:14','TERC:16','TERC:18','TERC:20','TERC:22','TERC:24','TERC:30')"
    return {
        "complete_cells_equal_by_woj": con.execute(
            "select woj, count(*), count(*) filter (where abs(v - wv) <= greatest(1e-6 * abs(wv), 0.51)) from add_b "
            f"where n = all_n and woj in {shared} group by 1 order by 1"
        ).fetchall(),
        "blocks_additive": con.execute(
            "select block_id, count(*), count(*) filter (where abs(v - wv) <= greatest(1e-6 * abs(wv), 0.51)) from add_b "
            "where n = all_n group by 1 having count(*) filter (where abs(v - wv) <= greatest(1e-6 * abs(wv), 0.51)) "
            "> 0.9 * count(*) order by 2 desc limit 8"
        ).fetchall(),
    }


def additive_seed_check(con) -> list:
    """In the blocks whose powiaty add up to the voivodeship, each seeded id against the other candidate: the
    voivodeship sum with the seeded id (as mapped) and with the id swapped to the other candidate."""
    return con.execute(
        """with good as (select block_id from add_b where n = all_n group by 1
                         having count(*) filter (where abs(v - wv) <= greatest(1e-6 * abs(wv), 0.51)) > 0.9 * count(*)),
           cells as (select * from add_b where block_id in (select block_id from good) and n = all_n)
        select a.name, a.geography_key, g.parent_key, count(*),
               count(*) filter (where abs(c.v - c.wv) <= greatest(1e-6 * abs(c.wv), 0.51))
        from dbw_area as a join geo as g on g.geography_key = a.geography_key
        join cells as c on c.woj = g.parent_key group by all order by 1, 2"""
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
    obs.annotate = lambda *a, **k: None
    new_step = STEP.read_text(encoding="utf-8")
    original_export = obs.export_lookups
    try:
        started = time.monotonic()
        con = connect()
        m = new_map(con, cat)
        note("dbw areas trial 1 new map", m)
        new_rows = con.sql("select source_code, geography_key from nm").to_arrow_table()

        def export_new(cat_, source, directory):
            paths, _ = original_export(cat_, source, directory)
            pq.write_table(new_rows, paths["geo_map"])
            return paths, dict(zip(new_rows.column(0).to_pylist(), new_rows.column(1).to_pylist(), strict=True))

        silver = obs.silver_blocks(cat, SOURCE)
        blocks, info = sample(con, silver)
        note("dbw areas trial 2 sample", {**info, "blocks": blocks, "minutes": round((time.monotonic() - started) / 60, 1),
                                          "cleanup_before": before})
        STEP.write_text(Path("dev/old_gold_gus_dbw_areas.sql").read_text(encoding="utf-8"), encoding="utf-8")
        try:
            run_a = run(NS_A, blocks)
        finally:
            STEP.write_text(new_step, encoding="utf-8")
        obs.export_lookups = export_new
        run_b = run(NS_B, blocks)
        again_b = run(NS_B, blocks)
        obs.export_lookups = original_export
        rej_a, rej_b = rejected(cat, NS_A), rejected(cat, NS_B)
        built_a, built_b = views(con, cat, NS_A, "a"), views(con, cat, NS_B, "b")
        note(
            "dbw areas trial 3 runs",
            {
                "A_main": run_a,
                "B_branch": run_b,
                "B_again": {k: again_b.get(k) for k in ("todo", "built", "rejected", "s")},
                "A_rejected": rej_a,
                "B_rejected": rej_b,
                "newly_rejected_by_B": sorted(set(rej_b) - set(rej_a)),
                "built_by_A_not_B": sorted(built_a - built_b),
            },
        )
        note("dbw areas trial 4 checks", checks(con, sorted(built_a & built_b)))
        note("dbw areas trial 5 additivity (woj, complete cells, equal)", additivity(con))
        note("dbw areas trial 6 seeded ids: cells of their voivodeship in additive blocks (all, equal)",
             additive_seed_check(con))
        note(
            "dbw areas trial 7 Poland spot values (block, area, date, value)",
            con.execute(
                "select o.block_id, o.geography_key, g.name_pl, o.date_key::varchar, o.value from o_b as o "
                "join s_b as s using (series_key) left join geo as g on g.geography_key = o.geography_key "
                "where s.is_total and o.geography_key in ('PL', 'TERC:12', 'TERC:1261', 'TERC:2402', 'TERC:2003', "
                "'TERC:1465', 'TERC:0265') and o.block_id = (select block_id from o_b where geography_key = 'TERC:2402' "
                "group by 1 order by count(*) limit 1) qualify row_number() over (partition by o.geography_key "
                "order by o.date_key desc, o.measure_key) = 1 order by 2"
            ).fetchall(),
        )
        con.close()
    except Exception:
        note("dbw areas trial failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
    finally:
        obs.export_lookups = original_export
        STEP.write_text(new_step, encoding="utf-8")
        note("dbw areas trial 8 cleanup", cleanup(cat, client))


if __name__ == "__main__":
    main()
