"""Read-only Dev probe (gold lane): is the newest day of a GDELT timeline file a complete day? For every volraw file
of bronze.gdelt_timeline: its last date versus its landing time, the value there, and, where a later file holds the
same topic and day, the later value. Counts only. Writes nothing. Never merged."""

from __future__ import annotations

import sys

import duckdb

from ingestion.common import bronze_files as bf
from ingestion.common.r2 import catalog
from ingestion.common.report import annotate


def main(argv) -> int:
    cat = bf.retry(catalog, "catalog")
    con = duckdb.connect()
    con.register("b", cat.load_table(("bronze", "gdelt_timeline")).scan().to_arrow())
    con.sql("""create table p as select topic_key, mode, raw_sha256, ingested_at, source_version,
        strptime(left(date_text, 8), '%Y%m%d')::date as day, try_cast(value_text as double) as value from b""")
    con.sql("""create table f as select raw_sha256, topic_key, mode, min(ingested_at) as ingested_at,
        min(source_version) as source_version, max(day) as last_day, min(day) as first_day, count(*) as points
        from p group by all""")

    def rows(q):
        return [list(map(str, r)) for r in con.sql(q).fetchall()]

    out = {
        "files_by_mode": rows("select mode, count(*) from f group by 1"),
        "last_day_minus_landing_day": rows(
            "select mode, datediff('day', cast(ingested_at as date), last_day) d, count(*) from f group by all "
            "order by 1, 2"),
        "volraw_last_day_value": rows(
            "select case when p.value = 0 then 'zero' else 'positive' end, count(*) from f join p using "
            "(raw_sha256) where f.mode = 'volraw' and p.day = f.last_day group by 1"),
        "volraw_second_last_day_value": rows(
            "select case when p.value = 0 then 'zero' else 'positive' end, count(*) from f join p using "
            "(raw_sha256) where f.mode = 'volraw' and p.day = f.last_day - 1 group by 1"),
        "volraw_zero_share_by_position": rows(
            "select datediff('day', p.day, f.last_day) pos, round(avg(case when p.value = 0 then 1 else 0 end), 3), "
            "count(*) from f join p using (raw_sha256) where f.mode = 'volraw' group by 1 order by 1 limit 6"),
        "last_day_later_copy": rows(
            "select case when e.value = 0 then 'earlier 0' else 'earlier >0' end, case when l.value > e.value then "
            "'later higher' when l.value = e.value then 'later same' else 'later lower' end, count(*) from f join p e "
            "on e.raw_sha256 = f.raw_sha256 and e.day = f.last_day join p l on l.topic_key = e.topic_key and l.mode "
            "= e.mode and l.day = e.day and l.ingested_at > e.ingested_at where f.mode = 'volraw' group by all"),
        "middle_day_later_copy": rows(
            "select case when l.value = e.value then 'same' else 'differs' end, count(*) from f join p e on "
            "e.raw_sha256 = f.raw_sha256 and e.day < f.last_day - 1 join p l on l.topic_key = e.topic_key and "
            "l.mode = e.mode and l.day = e.day and l.ingested_at > e.ingested_at where f.mode = 'volraw' group by 1"),
        "by_position_later_copy": rows(
            "select datediff('day', e.day, f.last_day) pos, case when l.value = e.value then 'same' when l.value > "
            "e.value then 'later higher' else 'later lower' end, count(*) from f join p e on e.raw_sha256 = "
            "f.raw_sha256 join p l on l.topic_key = e.topic_key and l.mode = e.mode and l.day = e.day and "
            "l.ingested_at > e.ingested_at where f.mode = 'volraw' group by all order by 1, 2"),
        "busiest_topic_last_8_days_newest_copy": rows(
            "with s as (select topic_key, day, value, datediff('day', day, max(day) over (partition by raw_sha256)) "
            "pos from p where mode = 'volraw' qualify row_number() over (partition by topic_key, day order by "
            "ingested_at desc) = 1), t as (select topic_key from s group by 1 order by sum(value) desc limit 1) "
            "select topic_key, day, value, pos from s where topic_key = (select topic_key from t) order by day desc "
            "limit 8"),
        "tone_last_day": rows(
            "select case when p.value = 0 then 'zero' else 'nonzero' end, count(*) from f join p using (raw_sha256) "
            "where f.mode = 'tone' and p.day = f.last_day group by 1"),
        "landing_hours": rows("select hour(ingested_at), count(*) from f group by 1 order by 1"),
    }
    annotate("notice", "gdelt last-day probe", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
