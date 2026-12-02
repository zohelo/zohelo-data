"""Dev trial (scratch only): Eurostat Polish NUTS codes by code (D47, gold queue item 3, open decision 3) on the
final code of the feature branch.

1. gold.dim_geography as the branch's model builds it: warehouse/models/gold/poc_dim_geography.sql rendered with
   Jinja (its macros from the macro files) and run over production silver.teryt_terc, silver.eurostat_codes (GEO),
   silver.wdi_countries, silver.bdl_units and the branch's seed nuts_pl; compared with production gold.dim_geography.
2. The eurostat rows of gold.map_geography from the branch's macro poc_geography__eurostat() over that dimension and
   the seed, then the shared map's last step (an area not in the dimension is '_X'); compared with production.
3. The seed's own tests, run over the same tables (warehouse/tests/eurostat_nuts_pl_*.sql, rendered).
4. One builder run (warehouse/observations.py, --trial) of the blocks given as arguments with the branch's map
   (the geo_map lookup file is replaced after the export) into zz_dev_nuts_pl: grain series_key x date_key, null keys,
   rows by key kind, Poland spot values. The namespace and prefix are removed at the end.

Reads production Silver and Gold; writes only to zz_dev_nuts_pl. At most 10 annotations. Deleted before merge.

python -m dev.nuts_pl_final <block> [<block> ...]
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import sys
import time
import traceback

import duckdb
import jinja2
import pyarrow.compute as pc
import pyarrow.parquet as pq
from pyiceberg.expressions import EqualTo

from ingestion.common import entity_tables as et
from ingestion.common.r2 import catalog, req, s3
from warehouse import entity
from warehouse import observations as obs

NS = "zz_dev_nuts_pl"
MACROS = ["warehouse/macros/poc_blocks.sql", "warehouse/macros/sources/oecd.sql", "warehouse/macros/sources/eurostat.sql"]


def note(title: str, data, level: str = "notice") -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} title={title}::{message}", flush=True)
    else:
        print(f"[{level}] {title}: {message}", flush=True)


def jinja_env() -> jinja2.Environment:
    env = jinja2.Environment(extensions=["jinja2.ext.do"])
    env.globals["ref"] = lambda name: "seed_nuts_pl" if name == "nuts_pl" else name
    env.globals["config"] = lambda **kwargs: ""
    for path in MACROS:
        module = env.from_string(Path(path).read_text(encoding="utf-8")).module
        for name in dir(module):
            if name.startswith("poc_"):
                env.globals[name] = getattr(module, name)
    return env


def render(env: jinja2.Environment, path: str) -> str:
    return env.from_string(Path(path).read_text(encoding="utf-8")).render()


def load(con, cat, name: str, table: tuple[str, str], row_filter=None) -> int:
    scan = cat.load_table(table).scan(row_filter=row_filter) if row_filter is not None else cat.load_table(table).scan()
    data = scan.to_arrow()
    con.register(f"{name}_arrow", data)
    con.execute(f"create or replace table {name} as select * from {name}_arrow")
    return data.num_rows


def files(paths: list[str]) -> str:
    return "read_parquet([" + ", ".join("'" + p.replace("'", "''") + "'" for p in paths) + "], union_by_name=true)"


def cleanup(cat, client) -> dict:
    bucket = req("STORAGE_LAKEHOUSE_BUCKET_NAME")
    gone = {"tables": 0, "objects": 0}
    for _ in range(3):
        listed = [t[1] for t in cat.list_tables(NS)] if (NS,) in cat.list_namespaces() else []
        if not listed:
            break
        for name in listed:
            with contextlib.suppress(Exception):
                cat.drop_table((NS, name))
                gone["tables"] += 1
        time.sleep(5)
    with contextlib.suppress(Exception):
        cat.drop_namespace(NS)
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/"):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            client.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            gone["objects"] += len(keys)
    gone["objects_left"] = sum(
        len(p.get("Contents", [])) for p in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=NS + "/")
    )
    gone["namespace_left"] = (NS,) in cat.list_namespaces()
    return gone


def main(blocks: list[str]) -> None:
    started = time.monotonic()
    cat, client = catalog(), s3()
    cleanup(cat, client)
    con = duckdb.connect()
    con.execute("SET memory_limit = '8GB'; SET preserve_insertion_order = false; SET threads = 8")
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    sizes = {
        "teryt_terc": load(con, cat, "teryt_terc", ("silver", "teryt_terc")),
        "eurostat_codes": load(con, cat, "eurostat_codes", ("silver", "eurostat_codes"), EqualTo("codelist_id", "GEO")),
        "wdi_countries": load(con, cat, "wdi_countries", ("silver", "wdi_countries")),
        "bdl_units": load(con, cat, "bdl_units", ("silver", "bdl_units")),
        "geo_old": load(con, cat, "geo_old", ("gold", "dim_geography")),
    }
    con.execute(
        "create table seed_nuts_pl as select * from read_csv('warehouse/seeds/nuts_pl.csv', header = true, columns = {"
        "'nuts_code': 'VARCHAR', 'nuts_level': 'INTEGER', 'name_en': 'VARCHAR', 'last_version': 'VARCHAR', "
        "'geography_key': 'VARCHAR', 'relation': 'VARCHAR', 'related_keys': 'VARCHAR', 'evidence': 'VARCHAR'})"
    )
    sizes["nuts_pl"] = q("select count(*) from seed_nuts_pl")[0][0]
    env = jinja_env()
    con.execute("create table geo_new as " + render(env, "warehouse/models/gold/poc_dim_geography.sql"))
    con.execute("create table poc_dim_geography as select * from geo_new")
    cols = [r[0] for r in q("select column_name from (describe geo_old)")]
    common = [c for c in cols if c in [r[0] for r in q("select column_name from (describe geo_new)")]]
    changed_cols = " or ".join(f"o.{c} is distinct from n.{c}" for c in common if c != "nuts_code")
    note(
        "nuts final 1 dim_geography (rows old/new, keys only old, keys only new by level, changed rows, podregions)",
        {
            "sizes": sizes,
            "rows": q("select (select count(*) from geo_old), (select count(*) from geo_new)")[0],
            "only_old": q("select geography_key from geo_old except select geography_key from geo_new")[:20],
            "only_new": q(
                "select level_name, count(*), min(geography_key), max(geography_key) from geo_new where geography_key not "
                "in (select geography_key from geo_old) group by 1 order by 1"
            ),
            "changed_other_columns": q(
                f"select o.geography_key from geo_old as o join geo_new as n using (geography_key) where {changed_cols}"
            )[:20],
            "nuts_code_changed": q(
                "select n.level_name, count(*) from geo_old as o join geo_new as n using (geography_key) "
                "where o.nuts_code is distinct from n.nuts_code group by 1"
            ),
            "podregions_with_nuts_code": q(
                "select count(*), count(nuts_code), count(distinct nuts_code) from geo_new where level_name = 'podregion'"
            )[0],
            "relations": q("select nuts_relation, count(*) from geo_new group by 1 order by 1"),
            "dup_keys": q("select count(*) - count(distinct geography_key) from geo_new")[0][0],
        },
    )
    module = env.from_string(Path("warehouse/macros/sources/eurostat.sql").read_text(encoding="utf-8")).module
    ctes = str(module.poc_geography__eurostat())
    con.execute("create table geo as select * from geo_new")
    con.execute(
        f"create table nm as with {ctes} select m.source_code, coalesce(g.geography_key, '_X') as geography_key "
        "from eurostat as m left join geo as g on m.geography_key = g.geography_key and g.geography_key <> '_X'"
    )
    old = cat.load_table(("gold", "map_geography")).scan(row_filter=EqualTo("source_system", "eurostat")).to_arrow()
    con.register("om_arrow", old)
    con.execute("create table om as select distinct source_code, geography_key from om_arrow")
    note(
        "nuts final 2 eurostat map (rows, mapped keys changed, PL codes from _X to an area, PL codes still _X, other codes changed)",
        {
            "rows_old_new": q("select (select count(*) from om), (select count(*) from nm)")[0],
            "codes_twice": q("select count(*) - count(distinct source_code) from nm")[0][0],
            "mapped_changed": q(
                "select o.source_code, o.geography_key, n.geography_key from om as o left join nm as n using (source_code) "
                "where o.geography_key <> '_X' and n.geography_key is distinct from o.geography_key"
            ),
            "pl_x_to_area": q(
                "select count(*), list(n.source_code || '=' || n.geography_key order by n.source_code)[1:12] from om as o "
                "join nm as n using (source_code) where o.geography_key = '_X' and n.geography_key <> '_X' "
                "and o.source_code like 'PL%'"
            )[0],
            "non_pl_x_to_area": q(
                "select count(*) from om as o join nm as n using (source_code) where o.geography_key = '_X' "
                "and n.geography_key <> '_X' and o.source_code not like 'PL%'"
            )[0][0],
            "pl_still_x": q("select list(source_code order by source_code) from nm where source_code like 'PL%' and geography_key = '_X'")[0][0],
            "pl_by_kind": q(
                "select split_part(geography_key, ':', 1), count(*) from nm where source_code like 'PL%' group by 1 order by 1"
            ),
            "keys_with_two_pl_codes": q(
                "select geography_key, list(source_code) from nm where source_code like 'PL%' and geography_key <> '_X' "
                "group by 1 having count(*) > 1"
            ),
        },
    )
    tests = {}
    for path in sorted(Path("warehouse/tests").glob("eurostat_nuts_pl_*.sql")):
        sql = render(env, str(path))
        tests[path.stem] = q(f"select count(*), list(to_json(t))[1:5] from ({sql}) as t")[0]
    note("nuts final 3 seed tests (failing rows, first rows)", tests)
    # 4. builder run with the branch's map, on the blocks given or, without arguments, the smallest production block
    # (by points in gold.eurostat_geography) for each family of changed codes, plus one block with podregions
    if not blocks:
        gg = cat.load_table(("gold", "eurostat_geography")).scan(
            selected_fields=("block_id", "geography_source_code", "geography_key", "points")
        ).to_arrow()
        con.register("gg_arrow", gg)
        con.execute(
            "create table bsize as select block_id, sum(points) as points, list(distinct geography_source_code) as codes "
            "from gg_arrow group by 1"
        )
        families = {
            "nuts2013_nuts3": "PL127", "nuts2013_nuts2": "PL12", "nuts2013_nuts1": "PL1", "nuts2003": "PL124",
            "nuts2010": "PL121", "stat2001": "PL07", "extra_regio": "PLZZ", "not_regionalised": "PLXX",
            "podregion": "PL911",
        }
        for family, code in families.items():
            found = q(
                f"select block_id from bsize where list_contains(codes, '{code}') and points < 2000000 "
                "order by points limit 1"
            )
            if found and found[0][0] not in blocks:
                blocks.append(found[0][0])
        picked = con.execute(
            "select block_id, points, len(codes) from bsize where list_contains(?, block_id) order by 1", [blocks]
        ).fetchall()
        note("nuts final 3b blocks picked (block, points, codes)", [list(r) for r in picked])
    run_out = {}
    if blocks:
        rows = con.sql("select source_code, geography_key from nm").to_arrow_table()
        original = obs.export_lookups

        def export_new(cat_, source, directory):
            paths, _ = original(cat_, source, directory)
            pq.write_table(rows, paths["geo_map"])
            return paths, dict(zip(rows.column(0).to_pylist(), rows.column(1).to_pylist(), strict=True))

        obs.export_lookups = export_new
        try:
            out = obs.run(["--source", "eurostat", "--trial", NS, "--minutes", "200", "--only", *blocks])
        finally:
            obs.export_lookups = original
        keep = ("result", "todo", "built", "rows", "silver_rows", "rejected", "failed", "not_loaded", "minutes")
        run_out = {k: out.get(k) for k in keep}
        entity._remote(con)
        state = {name: et.state(cat.load_table(t), obs.ENTITY) for name, t in obs.table_ids("eurostat", NS).items()}
        for name in ("observations", "series", "geography"):
            paths = [p for h in state[name].values() for p in h["paths"]]
            if paths:
                con.execute(f"create table {name[0]}_b as select * from {files(paths)}")
        note(
            "nuts final 4 builder run and checks (run, duplicates, null keys, PL codes by key, blocks)",
            {
                "run": run_out,
                "dup_series_x_date": q(
                    "select count(*) from (select series_key, date_key from o_b group by all having count(*) > 1)"
                )[0][0],
                "null_keys": q(
                    "select count(*) from o_b where series_key is null or measure_key is null or geography_key is null "
                    "or date_key is null or frequency is null or value is null"
                )[0][0],
                "one_code_two_keys": q(
                    "select count(*) from (select block_id, geography_source_code from g_b group by all "
                    "having count(distinct geography_key) > 1)"
                )[0][0],
                "pl_codes": q(
                    "select block_id, geography_source_code, geography_key, points from g_b "
                    "where geography_source_code like 'PL%' order by 1, 2"
                )[:80],
            },
        )
        note(
            "nuts final 5 rows by area kind (block, level_name of the area, rows, areas)",
            q(
                """select o.block_id, coalesce(g.level_name, o.geography_key), count(*), count(distinct o.geography_key)
                   from o_b as o left join geo as g on g.geography_key = o.geography_key group by all order by 1, 2"""
            ),
        )
        note(
            "nuts final 6 Poland spot values (block, area, name, nuts_relation, date, value, source code)",
            q(
                """select o.block_id, o.geography_key, left(g.name, 40), g.nuts_relation, o.date_key::varchar, o.value,
                          gg.geography_source_code
                   from o_b as o join s_b as s on s.series_key = o.series_key
                   left join geo as g on g.geography_key = o.geography_key
                   left join g_b as gg on gg.block_id = o.block_id and gg.geography_key = o.geography_key
                   where s.is_total and o.geography_key in ('PL', 'TERC:14', 'BDL:071412800000', 'NUTS:PL127',
                         'NUTS:PL12', 'NUTS:PL1', 'NUTS:PL07', 'NUTS:PLZZ', 'NUTS:PLXX', 'NUTS:PL91', 'BDL:011212100000')
                   qualify row_number() over (partition by o.block_id, o.geography_key order by o.date_key desc,
                                              o.measure_key) = 1
                   order by 1, 2 limit 45"""
            ),
        )
    note("nuts final 7 cleanup", {"cleanup": cleanup(cat, client), "minutes": round((time.monotonic() - started) / 60, 1)})


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception:
        note("nuts final failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        with contextlib.suppress(Exception):
            note("nuts final cleanup after failure", cleanup(catalog(), s3()))
        raise
