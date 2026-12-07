"""Dev probe (read-only, reliability lane, #2873 queue 7 Dec 18:10): how the Gold rows of gus_dbw are keyed by area,
and which O43 load-order group each block would have from its own Gold geography keys. Reads production
gold.gus_dbw_geography and gold.gus_dbw_measures. Writes nothing. At most 6 annotations. Deleted before merge.

python -m dev.dbw_area_groups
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


KIND = """case
  when geography_key in ('_X', '_Z') then geography_key
  when geography_key like 'TERC:%' or geography_key like 'BDL:%' or geography_key like 'NUTS:PL%' then 'polish_region'
  when geography_key like 'NUTS:%' then 'other_region'
  else 'country_or_aggregate:' || geography_key end"""


def main() -> None:
    cat = catalog()
    con = duckdb.connect()
    q = lambda sql: [list(r) for r in con.execute(sql).fetchall()]  # noqa: E731
    geo = cat.load_table(("gold", "gus_dbw_geography"))
    con.register("g", geo.scan().to_arrow())
    note("dbw geography table", {"rows": q("select count(*), count(distinct block_id), sum(points) from g"),
                                 "props": {k: v for k, v in geo.properties.items() if k.startswith("zohelo")}})
    note("dbw points by key kind", q(f"select {KIND} as kind, count(*) codes, count(distinct block_id) blocks, "
                                     "sum(points) points from g group by 1 order by 4 desc limit 20"))
    note("dbw blocks by O43 group (from Gold keys)", q(
        "select grp, count(*) from (select block_id, case "
        "when bool_or(geography_key like 'TERC:%' or geography_key like 'BDL:%' or geography_key like 'NUTS:PL%') then 0 "
        "when bool_or(geography_key not in ('_X','_Z') and geography_key not like 'TERC:%' and geography_key not like "
        "'BDL:%' and geography_key not like 'NUTS:%') then 1 else 2 end grp from g group by 1) group by 1 order by 1"))
    note("dbw top unmatched codes", q(
        "select regexp_replace(geography_source_code, ' #[0-9]+$', '') name, count(distinct block_id) blocks, sum(points) "
        "from g where geography_key = '_X' group by 1 order by 3 desc limit 25"))
    m = cat.load_table(("gold", "gus_dbw_measures"))
    con.register("m", m.scan(selected_fields=("block_id", "points", "areas", "points_geography_unmatched")).to_arrow())
    note("dbw measures unmatched", q(
        "select count(*), count(distinct block_id), sum(points), sum(points_geography_unmatched), "
        "count(distinct block_id) filter (where areas <= 1) from m"))


if __name__ == "__main__":
    main()
