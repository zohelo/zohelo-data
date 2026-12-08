"""Dev probe 2 (read-only, gold lane, #3216): grain and make-up of production gold.measure_dimensions (22,748 rows,
ceiling 11,500) and gold.metrics_lei_issued (463, ceiling 350). Writes nothing. Deleted before merge.

python -m dev.ceiling_probe2
"""

from __future__ import annotations

import duckdb

from dev.unemployment_ceiling_probe import note
from ingestion.common.r2 import catalog


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    con.register("d", cat.load_table("gold.measure_dimensions").scan().to_arrow())
    con.register("l", cat.load_table("gold.metrics_lei_issued").scan().to_arrow())
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "ceil 1 measure_dimensions",
        {
            "rows": q("select count(*), count(distinct measure_key) from d"),
            "dup_measure_dimension": q(
                "select count(*) from (select measure_key, dimension from d group by all having count(*) > 1)"
            ),
            "by_dimension": q("select dimension, count(*) from d group by 1 order by 2 desc limit 12"),
            "by_source": q(
                "select split_part(measure_key, ':', 1), count(distinct measure_key), count(*) from d "
                "group by 1 order by 3 desc limit 15"
            ),
        },
    )
    note(
        "ceil 2 lei_issued",
        {
            "rows": q("select count(*) from l"),
            "dup_series_date": q(
                "select count(*) from (select series_key, date_key from l group by all having count(*) > 1)"
            ),
            "by": q(
                "select source_system, measure_key, frequency, geography_level, count(*), count(distinct geography_key), "
                "min(date_key), max(date_key) from l group by all order by 5 desc limit 12"
            ),
        },
    )


if __name__ == "__main__":
    main()
