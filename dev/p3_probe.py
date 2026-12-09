"""Read-only probe for #3649 (start of P3): checks A (combinations and slots), B (value types, delimiters), C (age
codes that map exact). Deleted before any merge. Output: annotations and $DEV_OUTPUT_DIR/p3_probe.json."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ingestion.common.report import annotate
from ops.gold_keys import connect

OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
TABLES = {"eurostat": "gold.eurostat_series", "gus_bdl": "gold.gus_bdl_series", "gus_dbw": "gold.gus_dbw_series",
          "dbt": "gold.dim_series"}  # fmt: skip
EXACT = (
    r"^(TOTAL|_T|UNK|Y\d+|Y\d+-\d+|Y_GE\d+|Y_LT\d+|Y\d+T\d+|M\d+(-\d+)?)$|"
    r"^(\d+ ?- ?\d+|\d+) (lat|lata|rok)( i więcej)?$|^ogółem$"
)


def pairs(table: str) -> str:
    """One row per (series, key, value) of breakdown_json."""
    block = "source_system || ':' || block_id" if table == "gold.dim_series" else "block_id"
    return f"""
        select {block} as dataset, breakdown_json as j, k,
               json_type(breakdown_json, '$."' || k || '"') as t,
               json_extract_string(breakdown_json, '$."' || k || '"') as v
        from (select *, unnest(json_keys(breakdown_json)) as k from r2.{table} where breakdown_json is not null)
    """


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    report: dict = {}
    for name, table in TABLES.items():
        r: dict = {}
        try:
            block = "source_system || ':' || block_id" if name == "dbt" else "block_id"
            con.execute(f"""create or replace temp table e as
                select {block} as dataset, count(*) as series, count(distinct breakdown_json) as combos,
                       max(coalesce(len(json_keys(breakdown_json)), 0)) as dims
                from r2.{table} group by all""")
            row = con.execute("""select sum(combos), sum(series), max(combos), count(*),
                count(*) filter (where dims > 8), max(dims) from e""").fetchone()
            r["A"] = dict(zip(["combos", "series", "largest", "datasets", "over8", "max_dims"], row, strict=True))
            r["A"]["over8_examples"] = con.execute(
                "select dataset, dims, combos from e where dims > 8 order by dims desc limit 10"
            ).fetchall()
            con.execute(f"create or replace temp table p as {pairs(table)}")
            r["B"] = con.execute(r"""select t, count(*), count(*) filter (where regexp_matches(k || coalesce(v, ''),
                '[;=\\]')) from p group by all""").fetchall()
            r["C"] = con.execute(f"""
                with a as (select v, count(*) as n from p
                           where lower(k) in ('age', 'wiek', 'age_group', 'przedziały wieku', 'grupy wieku')
                              or lower(k) like '%wiek%'
                              or regexp_matches(coalesce(v, ''), '^(\\d+ ?- ?\\d+|\\d+) (lat|lata|rok)')
                           group by v)
                select case when regexp_matches(coalesce(v, ''), '{EXACT}') then 'exact' else 'other' end,
                       count(*), sum(n), list(v order by n desc)[1:15] from a group by 1""").fetchall()
        except Exception as exc:
            r["error"] = f"{type(exc).__name__}: {str(exc)[:500]}"
        report[name] = r
        annotate("notice", f"p3 probe {name}", json.loads(json.dumps(r, default=str)))
    (OUT / "p3_probe.json").write_text(json.dumps(report, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
