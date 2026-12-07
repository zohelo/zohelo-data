"""Dev probe 2 (read-only, gold lane): details behind probe 1 - production grain_check rows, the gugik_prg blocks in
build_check / dim_measure / fact_daily, snapshot times, the current map_geography keys of the Eurostat codes that are
_X or point to missing NUTS:<aggregate> areas in gold.eurostat_geography, and whether that table's map digest is
current. Writes nothing. At most 10 annotations. Deleted before merge.

python -m dev.gold_stage_probe2
"""

from __future__ import annotations

import datetime as dt

import duckdb
from pyiceberg.expressions import EqualTo, In

from dev.gold_stage_probe import note
from ingestion.common.r2 import catalog
from warehouse import observations as obs


def snap(t) -> str | None:
    s = t.current_snapshot()
    return dt.datetime.fromtimestamp(s.timestamp_ms / 1000, dt.timezone.utc).isoformat() if s else None


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731

    def reg(name: str, arrow) -> None:
        con.register(name, arrow)

    try:
        t = cat.load_table(("gold", "grain_check"))
        reg("gc", t.scan().to_arrow())
        note("stage2 1 grain_check", {"snapshot": snap(t), "rows": q("select * from gc limit 10")})
    except Exception as exc:
        note("stage2 1 grain_check failed", repr(exc)[:500])

    try:
        t = cat.load_table(("gold", "build_check"))
        reg("bc", t.scan(row_filter=EqualTo("source_system", "gugik_prg")).to_arrow())
        tm = cat.load_table(("gold", "dim_measure"))
        reg("dm", tm.scan(row_filter=EqualTo("source_system", "gugik_prg")).to_arrow())
        tf = cat.load_table(("gold", "fact_daily"))
        reg("fd", tf.scan(selected_fields=("series_key", "date_key", "value")).to_arrow())
        note(
            "stage2 2 gugik_prg curated",
            {
                "build_check_snapshot": snap(t),
                "dim_measure_snapshot": snap(tm),
                "fact_daily_snapshot": snap(tf),
                "build_check": q("select block_id, row_count, series, rows_geography_unmatched, first_date, note from bc"),
                "dim_measure": q("select * exclude (measure_name) from dm limit 5"),
                "fact_daily_prg": q(
                    "select split_part(series_key, '|', 1), count(*), min(date_key), max(date_key), sum(value) from fd "
                    "where series_key like 'gugik_prg:%' group by 1"
                ),
                "fact_daily_prg_x": q("select count(*) from fd where series_key like 'gugik_prg:%|_X|%'"),
            },
        )
    except Exception as exc:
        note("stage2 2 gugik_prg curated failed", repr(exc)[:800])

    try:
        silver = cat.load_table(("silver", "prg_address_points"))
        note("stage2 3 silver.prg_address_points", {"snapshot": snap(silver)})
    except Exception as exc:
        note("stage2 3 silver.prg_address_points missing", repr(exc)[:300])

    try:
        geo = cat.load_table(("gold", "eurostat_geography"))
        reg("eg", geo.scan().to_arrow())
        tmap = cat.load_table(("gold", "map_geography"))
        reg("mg", tmap.scan(row_filter=EqualTo("source_system", "eurostat")).to_arrow())
        tdim = cat.load_table(("gold", "dim_geography"))
        reg("dg", tdim.scan(selected_fields=("geography_key",)).to_arrow())
        geo_map = {r[0]: r[1] for r in con.execute("select source_code, geography_key from mg").fetchall()}
        try:
            remapped, digest = obs.remapped_blocks(geo, geo_map, obs.SOURCES["eurostat"].get("map_code"))
            remap = {"blocks_to_remap": len(remapped), "digest_now": digest}
        except Exception as exc:
            remap = {"remapped_blocks_failed": repr(exc)[:300]}
        note(
            "stage2 4 eurostat_geography vs current map",
            {
                "geography_snapshot": snap(geo),
                "map_snapshot": snap(tmap),
                "digest_on_table": geo.properties.get(obs.MAP_DIGEST),
                **remap,
                "x_codes_now_mapped_to": q(
                    "select coalesce(m.geography_key, 'not in map'), count(distinct e.geography_source_code), sum(e.points), "
                    "(list(distinct e.geography_source_code))[1:6] from eg e left join mg m on m.source_code = e.geography_source_code "
                    "where e.geography_key = '_X' group by 1 order by 3 desc limit 12"
                ),
                "missing_keys_now_mapped_to": q(
                    "select e.geography_key, coalesce(m.geography_key, 'not in map'), (m.geography_key in (select geography_key from dg)), "
                    "sum(e.points) from eg e left join mg m on m.source_code = e.geography_source_code "
                    "where e.geography_key not in ('_X', '_Z') and e.geography_key not in (select geography_key from dg) "
                    "group by 1, 2, 3 order by 4 desc limit 12"
                ),
            },
        )
    except Exception as exc:
        note("stage2 4 eurostat failed", repr(exc)[:800])

    for s in ("gugik_prg", "nbp", "world_bank_wdi", "gus_bdl", "gus_dbw"):
        try:
            g = cat.load_table(("gold", f"{s}_geography"))
            reg(f"g_{s}", g.scan().to_arrow())
            note(
                f"stage2 5 {s}_geography",
                {
                    "snapshot": snap(g),
                    "x": q(f"select count(*), sum(points) from g_{s} where geography_key = '_X'"),
                    "all": q(f"select count(*), sum(points) from g_{s}"),
                },
            )
        except Exception as exc:
            note(f"stage2 5 {s} no per-block table", repr(exc)[:150])


if __name__ == "__main__":
    main()
