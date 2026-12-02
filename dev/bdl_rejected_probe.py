"""Dev probe (read-only): why GUS BDL subgroups P2552 and P2798 give no Gold row (gold lane, #2873 gold item 4).

Reads the two Silver files and their rows of silver.bdl_variables; annotates rows, values, signs, channels, years,
labels and the not-loaded reasons of the current rule. Writes nothing. Deleted before merge.

python -m dev.bdl_rejected_probe
"""

from __future__ import annotations

import traceback

from dev.bdl_periods_probe import connect, files, note
from ingestion.common.r2 import catalog
from warehouse import observations as obs

SUBS = ("P2552", "P2798")


def main() -> None:
    cat = catalog()
    con = connect()
    blocks = obs.silver_blocks(cat, "gus_bdl")
    var = cat.load_table(("silver", "bdl_variables")).scan(
        row_filter="subgroup_id in ('P2552', 'P2798')",
        selected_fields=("subgroup_id", "variable_id", "n1", "n2", "n3", "n4", "n5", "level", "measure_unit_name"),
    ).to_arrow()
    con.register("v", var)
    names = cat.load_table(("gold", "coverage")).scan(
        row_filter="source = 'gus_bdl'", selected_fields=("block_id", "block_name")
    ).to_arrow()
    con.register("nm", names)
    for sub in SUBS:
        paths = blocks.get(sub, {}).get("paths", [])
        if not paths:
            note(f"bdl rejected {sub}", {"silver_files": 0})
            continue
        con.execute(f"create or replace table s as select * from {files(paths)}")
        q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
        note(
            f"bdl rejected {sub} 1",
            {
                "name": q(f"select distinct block_name from nm where block_id = '{sub}'"),
                "columns": [r[0] for r in q("describe s")],
                "rows, with value, value 0, null year": q(
                    "select count(*), count(value), count(*) filter (where value = 0), count(*) - count(year) from s"
                )[0],
                "channel, attribute, rows, with value, zeros": q(
                    "select channel, attribute, count(*), count(value), count(*) filter (where value = 0) from s "
                    "group by all order by 3 desc limit 15"
                ),
                "value_text sample": q("select value_text, count(*) from s group by 1 order by 2 desc limit 10"),
                "years": q("select min(year), max(year), count(distinct year) from s")[0],
                "label sets (dimension_values, unit, rows, with value)": q(
                    "select dimension_values, measure_unit, count(*), count(value) from s group by all "
                    "order by 1 limit 20"
                ),
                "units": q("select unit_code_scheme, count(distinct unit_code), count(*) from s group by 1"),
                "variables": q(f"select n1, n2, n3, level, measure_unit_name from v where subgroup_id = '{sub}' limit 12"),
                "source_version": q("select distinct source_version from s limit 3"),
            },
        )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        note("bdl rejected probe failed", {"traceback": traceback.format_exc()[-3000:]}, "error")
        raise
