"""Dev probe (read-only, gold lane, #3216): why production gold.metrics_registered_unemployment_rate has 122,610
rows against its 56,000 ceiling. Rows by source, frequency and geography level; duplicates by series_key x date_key
and by measure_key x geography_key x date_key; first and last dates; and gold.metrics_lei_issued and
gold.poc_measure_dimensions sizes. Writes nothing. Deleted before merge.

python -m dev.unemployment_ceiling_probe
"""

from __future__ import annotations

import json
import os

import duckdb

from ingestion.common.r2 import catalog


def note(title: str, data) -> None:
    message = json.dumps(data, default=str, separators=(",", ":"), ensure_ascii=False)[:3880]
    message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice title={title}::{message}", flush=True)
    else:
        print(f"[notice] {title}: {message}", flush=True)


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    t = cat.load_table("gold.metrics_registered_unemployment_rate")
    con.register("m", t.scan().to_arrow())
    snap = t.current_snapshot()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    note(
        "unemp 1 rows by source, frequency, level (rows, series, geos, first, last)",
        {
            "snapshot_ms": snap.timestamp_ms if snap else None,
            "total": q("select count(*) from m"),
            "by": q(
                "select source_system, frequency, geography_level, count(*), count(distinct series_key), "
                "count(distinct geography_key), min(date_key), max(date_key) from m group by all order by 1, 2, 3"
            ),
        },
    )
    note(
        "unemp 2 duplicates",
        {
            "series_x_date": q(
                "select count(*) from (select series_key, date_key from m group by all having count(*) > 1)"
            ),
            "measure_geo_date": q(
                "select count(*) from (select measure_key, geography_key, date_key from m group by all having count(*) > 1)"
            ),
            "full_row": q("select count(*) - (select count(*) from (select distinct * from m)) from m"),
            "measures": q("select measure_key, unit, unit_published, count(*) from m group by all order by 1"),
        },
    )
    note(
        "unemp 3 powiat rows by source and year",
        q(
            "select source_system, year, count(*) from m where geography_level ilike '%powiat%' "
            "group by all order by 1, 2"
        ),
    )
    note(
        "unemp 4 Poland spot (source, date, value)",
        q(
            "select source_system, date_key, value from m where geography_key = 'PL' "
            "and date_key in (select max(date_key) from m where geography_key = 'PL' group by source_system) order by 1"
        ),
    )
    sizes = {}
    for name in ("gold.metrics_lei_issued", "gold.measure_dimensions"):
        try:
            s = cat.load_table(name).current_snapshot()
            sizes[name] = s.summary.get("total-records") if s and s.summary is not None else None
        except Exception as exc:  # noqa: BLE001
            sizes[name] = f"{type(exc).__name__}: {str(exc)[:100]}"
    note("unemp 5 other over-ceiling tables", sizes)


if __name__ == "__main__":
    main()
