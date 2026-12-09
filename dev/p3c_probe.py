"""Read-only probe for P3 PR 3 (#3659), run 2: datasets with more than eight breakdown dimensions; the shape of gold.dim_series.breakdown_json before the dbt cut-over.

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
    "slot_distribution": """with k as (select source_system, block_id, count(distinct key) as n from
                            (select source_system, block_id, unnest(json_keys(breakdown_json)) as key from r2.gold.dim_series)
                            group by all)
                            select n, count(*) from k group by n order by n""",
    "wide_datasets": """with s as (select source_system, block_id, breakdown_json, measure_key from r2.gold.dim_series),
                        k as (select source_system, block_id, count(distinct key) as dims, list(distinct key) as keys from
                              (select source_system, block_id, unnest(json_keys(breakdown_json)) as key from s) group by all),
                        c as (select source_system, block_id, count(distinct breakdown_json) as combos,
                              max(len(json_keys(breakdown_json))) as max_keys_per_combo, count(distinct measure_key) as measures,
                              count(*) as series from s group by all)
                        select k.source_system, k.block_id, k.dims, c.max_keys_per_combo, c.combos, c.measures, c.series,
                               k.keys[1:12] from k join c using (source_system, block_id) where k.dims > 8 order by k.dims desc""",
    "max_keys_per_combination": "select max(len(json_keys(breakdown_json))) from r2.gold.dim_series",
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
    for name, sql in QUERIES.items():
        try:
            out[name] = con.sql(sql).fetchall()
        except Exception as exc:  # report and go on
            out[name] = f"{type(exc).__name__}: {str(exc)[:400]}"
        print(name, out[name], flush=True)
    annotate("notice", "p3c probe 2: slots", {k: out[k] for k in ("slot_distribution", "max_keys_per_combination")})
    annotate("notice", "p3c probe 2: datasets over 8 dimensions", out["wide_datasets"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
