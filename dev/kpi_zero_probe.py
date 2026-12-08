"""Dev probe (read-only, gold lane, #3602): the zeros of eurostat:DEMO_R_PJANAGGR3:NR in production Gold (areas, years,
status) and the Silver rows behind them, and the duplicates by area x date of the Eurostat monthly unemployment rate
without the under-25 measure. Writes nothing. Deleted before merge.

python -m dev.kpi_zero_probe
"""

from __future__ import annotations

import duckdb
from pyiceberg.expressions import EqualTo, In

from dev.kpi_metrics_trial import note
from ingestion.common.r2 import catalog


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    a = cat.load_table("gold.fact_annual").scan(
        row_filter=EqualTo("measure_key", "eurostat:DEMO_R_PJANAGGR3:NR"),
        selected_fields=("series_key", "geography_key", "date_key", "value", "observation_status_key", "period_label",
                         "source_version"),
    ).to_arrow()
    con.register("a", a)
    note(
        "zero 1 DEMO_R_PJANAGGR3 zeros by area (area, rows, first, last, statuses)",
        q(
            "select geography_key, count(*), min(date_key), max(date_key), string_agg(distinct observation_status_key, ',') "
            "from a where value = 0 group by 1 order by 2 desc"
        ),
    )
    note(
        "zero 2 the same areas: non-zero rows (area, rows, min, max)",
        q(
            "select geography_key, count(*), min(value), max(value) from a where value <> 0 and geography_key in "
            "(select geography_key from a where value = 0) group by 1 order by 1"
        ),
    )
    try:
        s = cat.load_table("silver.eurostat_observations")
        names = [f.name for f in s.schema().fields]
        note("zero 3 silver columns", names[:40])
    except Exception as exc:  # noqa: BLE001
        note("zero 3 silver table", f"{type(exc).__name__}: {str(exc)[:200]}")
    m = cat.load_table("gold.fact_monthly").scan(
        row_filter=In("measure_key", ["eurostat:UNE_RT_M:PC_ACT:TOTAL"]),
        selected_fields=("series_key", "geography_key", "date_key"),
    ).to_arrow()
    con.register("m", m)
    ser = cat.load_table("gold.dim_series").scan(
        row_filter=EqualTo("measure_key", "eurostat:UNE_RT_M:PC_ACT:TOTAL"), selected_fields=("series_key", "is_total")
    ).to_arrow()
    con.register("s", ser)
    note(
        "zero 4 UNE_RT_M TOTAL total series: rows, duplicates by area x date",
        q(
            "select count(*), (select count(*) from (select geography_key, date_key from m join s using (series_key) "
            "where is_total and geography_key <> '_X' group by all having count(*) > 1)) "
            "from m join s using (series_key) where is_total and geography_key <> '_X'"
        ),
    )


if __name__ == "__main__":
    main()
