"""Read-only probe for P3 PR 3 (#3659): the shape of gold.dim_series.breakdown_json before the dbt cut-over.

Reads production gold.dim_series (R2 attached READ_ONLY through ops.gold_keys.connect()); writes nothing. Reports:
keys a JSON path cannot address ('.' or '[' in the key, which json_extract_string(breakdown_json, '$.' || key) in
measure_dimensions reads as NULL), JSON texts that give the same canonical in one dataset, datasets in two Gold blocks,
NULL block_id / breakdown_json, non-string values, repeated keys, and the map tables. Deleted before the merge.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingestion.common.report import annotate  # noqa: E402
from ops import gold_keys  # noqa: E402

ESC = "replace(replace(replace({x}, '\\', '\\\\'), ';', '\\;'), '=', '\\=')"

QUERIES = {
    "rows": """select count(*), count(*) filter (where block_id is null), count(*) filter (where breakdown_json is null),
                      count(distinct source_system), count(distinct source_system || ':' || block_id),
                      count(distinct gold_block) from r2.gold.dim_series""",
    "pathless_keys": """select source_system, k, count(*) from (select source_system, unnest(json_keys(breakdown_json)) as k
                        from r2.gold.dim_series) where k like '%.%' or k like '%[%' or k like '%"%' group by all
                        order by 3 desc limit 40""",
    "non_string_values": """select source_system, json_type(e.value) as t, count(*) from r2.gold.dim_series as s,
                            json_each(s.breakdown_json) as e where json_type(e.value) <> 'VARCHAR' group by all
                            order by 3 desc limit 20""",
    "repeated_keys": """select count(*) from r2.gold.dim_series
                        where len(json_keys(breakdown_json)) <> len(list_distinct(json_keys(breakdown_json)))""",
    "datasets_in_two_blocks": """select source_system, block_id, list(distinct gold_block) from r2.gold.dim_series
                                 group by all having count(distinct gold_block) > 1 limit 20""",
    "max_slots": """select max(n) from (select source_system, block_id, count(distinct k) as n from
                    (select source_system, block_id, unnest(json_keys(breakdown_json)) as k from r2.gold.dim_series)
                    group by all)""",
    "label_json": """select source_system, count(*) from r2.gold.dim_series where breakdown_label_json is not null
                     group by all order by 2 desc limit 30""",
    "json_formats": """select source_system, regexp_matches(breakdown_json, '": "') as spaced, count(*)
                       from r2.gold.dim_series group by all order by 1, 2 limit 120""",
    "maps": """select 'map_sex', count(*) from r2.gold_stage.map_sex union all
               select 'map_age', count(*) from r2.gold_stage.map_age""",
    "measure_dimensions": "select count(*), count(distinct measure_key) from r2.gold.measure_dimensions",
    "kpi_dimension": "select count(*) from r2.gold.kpi_dimension",
}

CANONICAL = f"""
with texts as (select distinct source_system, block_id, breakdown_json from r2.gold.dim_series),
pairs as (
    select t.source_system, t.block_id, t.breakdown_json,
        coalesce(array_to_string(list_transform(list_sort(list({{'d': e.key, 'c': e.value ->> '$'}})),
            lambda x: {ESC.format(x='x.d')} || '=' || {ESC.format(x='x.c')}), ';'), '') as canonical
    from texts as t left join json_each(t.breakdown_json) as e on true
    group by all
)
select source_system, block_id, count(*) as texts, count(distinct canonical) as canonicals,
       any_value(breakdown_json) as example
from pairs group by all having count(*) <> count(distinct canonical) order by 3 desc limit 30
"""


def main() -> int:
    con = gold_keys.connect()
    out = {}
    for name, sql in {**QUERIES, "same_canonical": CANONICAL}.items():
        try:
            out[name] = con.sql(sql).fetchall()
        except Exception as exc:  # report and go on
            out[name] = f"{type(exc).__name__}: {str(exc)[:400]}"
        print(name, out[name], flush=True)
    annotate("notice", "p3c probe: dim_series shape", {k: out[k] for k in ("rows", "repeated_keys", "max_slots",
                                                                           "maps", "measure_dimensions",
                                                                           "kpi_dimension", "datasets_in_two_blocks")})
    annotate("notice", "p3c probe: keys and values", {k: out[k] for k in ("pathless_keys", "non_string_values",
                                                                          "same_canonical")})
    annotate("notice", "p3c probe: json formats and labels", {k: out[k] for k in ("json_formats", "label_json")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
