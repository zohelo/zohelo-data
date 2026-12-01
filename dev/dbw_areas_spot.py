"""Dev check (scratch only): Poland spot values of the DBW area map on the final code (D46), two blocks built with
the branch's map into zz_dev_dbw_areas_b, read back, and removed. Deleted before merge.

python -m dev.dbw_areas_spot
"""

from __future__ import annotations

import traceback

import pyarrow.parquet as pq

from dev import dbw_areas_trial as t
from ingestion.common.r2 import catalog, s3
from warehouse import observations as obs

BLOCKS = ["1640_143_93_4", "875_143_95_1"]
AREAS = ("PL", "TERC:24", "TERC:2402", "TERC:2003", "TERC:1261", "TERC:1465", "TERC:0265", "TERC:1601")


def main() -> None:
    cat, client = catalog(), s3()
    t.cleanup(cat, client)
    obs.annotate = lambda *a, **k: None
    original = obs.export_lookups
    try:
        con = t.connect()
        m = t.new_map(con, cat)
        rows = con.sql("select source_code, geography_key from nm").to_arrow_table()

        def export_new(cat_, source, directory):
            paths, _ = original(cat_, source, directory)
            pq.write_table(rows, paths["geo_map"])
            return paths, dict(zip(rows.column(0).to_pylist(), rows.column(1).to_pylist(), strict=True))

        obs.export_lookups = export_new
        run = t.run(t.NS_B, BLOCKS)
        obs.export_lookups = original
        t.views(con, cat, t.NS_B, "b")
        paths = [p for h in t.et.state(cat.load_table((t.NS_B, "gus_dbw_measures")), obs.ENTITY).values() for p in h["paths"]]
        con.execute(f"create table m_b as select * from {t.files(paths)}")
        listed = ", ".join(f"'{a}'" for a in AREAS)
        t.note(
            "dbw areas spot 1 run and checks",
            {
                "old_mapped_changed": m["old_mapped_changed"],
                "run": run,
                "dup": con.execute(
                    "select count(*) from (select series_key, date_key from o_b group by all having count(*) > 1)"
                ).fetchone()[0],
                "by_level": con.execute(
                    "select block_id, case when geography_key like 'TERC:____' then 'powiat' else geography_key end, "
                    "count(*), count(distinct geography_key) from o_b where geography_key like 'TERC:____' "
                    "or geography_key in ('_X', 'PL') group by all order by 1, 2"
                ).fetchall(),
            },
        )
        t.note(
            "dbw areas spot 2 newest total values (block, measure, area, name, date, value, source code)",
            con.execute(
                f"""select o.block_id, left(m.measure_name, 70), o.geography_key, g.name_pl, o.date_key::varchar,
                           o.value, gg.geography_source_code
                    from o_b as o join s_b as s using (series_key) join m_b as m on m.measure_key = o.measure_key
                    left join geo as g on g.geography_key = o.geography_key
                    left join g_b as gg on gg.block_id = o.block_id and gg.geography_key = o.geography_key
                    where s.is_total and o.geography_key in ({listed})
                    qualify row_number() over (partition by o.block_id, o.geography_key
                                               order by o.date_key desc, o.measure_key) = 1
                    order by 1, 3"""
            ).fetchall(),
        )
    except Exception:
        t.note("dbw areas spot failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
    finally:
        obs.export_lookups = original
        t.note("dbw areas spot 3 cleanup", t.cleanup(cat, client))


if __name__ == "__main__":
    main()
