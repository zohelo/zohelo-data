"""Dev probe (read-only, reliability lane, #3216): what the rows of the three Gold tables over their row ceiling
in platform build 47943963184 are. Reads production gold.metrics_registered_unemployment_rate,
gold.metrics_lei_issued and gold.measure_dimensions. Writes nothing. At most 8 annotations. Deleted before merge.

python -m dev.ceiling_probe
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
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    u = cat.load_table(("gold", "metrics_registered_unemployment_rate"))
    con.register("u", u.scan().to_arrow())
    note("rur by source", q(
        "select source_system, frequency, geography_level, count(*) n, count(distinct series_key) s, "
        "count(distinct geography_key) g, min(date_key) d0, max(date_key) d1 from u group by all order by 1,2,3"))
    note("rur duplicates", q(
        "select count(*) n, count(distinct (series_key, date_key)) k, "
        "count(distinct (source_system, measure_key, geography_key, date_key)) k2 from u"))
    note("rur measures", q("select source_system, measure_key, count(*) from u group by all order by 3 desc limit 20"))
    note("rur snapshots", [[s.snapshot_id, s.timestamp_ms, (s.summary.additional_properties if s.summary else {}).get("total-records")]
                           for s in list(u.snapshots())[-4:]])
    lei = cat.load_table(("gold", "metrics_lei_issued"))
    con.register("l", lei.scan().to_arrow())
    note("lei by source", q(
        "select source_system, frequency, geography_level, count(*), count(distinct geography_key), min(date_key), "
        "max(date_key) from l group by all order by 1,2,3"))
    md = cat.load_table(("gold", "measure_dimensions"))
    con.register("m", md.scan().to_arrow())
    note("measure_dimensions", q(
        "select count(*), count(distinct measure_key), count(distinct (measure_key, dimension)) from m"))
    note("measure_dimensions by source", q(
        "select split_part(measure_key, ':', 1) src, count(*) n, count(distinct measure_key) mk from m "
        "group by 1 order by 2 desc limit 30"))


if __name__ == "__main__":
    main()
