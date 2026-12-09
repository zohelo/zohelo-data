"""Read-only probe for #3652 (P3 PR 2): the age and sex slots of the GUS BDL and GUS DBW per-block series (which
subgroup slot or DBW dimension holds which codes, with series counts). Deleted before any merge. Output: CSV text in
the job log between BEGIN/END markers, and a summary annotation per part."""

from __future__ import annotations

import os
from pathlib import Path
import traceback

from ingestion.common.report import annotate
from ops.gold_keys import connect

OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
AGEISH = (
    r"(\d+ ?- ?\d+ (lat|lata)|\d+ (lat|lata|rok)( i więcej| i mniej| i starsze)?$|lat i więcej|lat i mniej|"
    r"poniżej \d+ lat|produkcyjn|mobiln|wieku|roku życia|miesi|niemowl)"
)

STEPS = [
    (
        "bdl_labels",
        """with c as (select block_id, breakdown_json, count(*) as series from r2.gold.gus_bdl_series group by all),
           p as (select block_id, series,
                 unnest(map_entries(json_transform(breakdown_json, '"MAP(VARCHAR, VARCHAR)"')), recursive := true)
                 from c)
           select block_id, key as k, value as label, sum(series) as series from p group by all""",
    ),
    (
        "bdl_slots",
        f"""with s as (select distinct block_id, k from bdl_labels
                     where regexp_matches(lower(label), '{AGEISH}') or lower(label) in ('kobiety', 'mężczyźni')),
           n as (select block_id, any_value(block_name) as block_name from r2.gold.coverage
                 where source = 'gus_bdl' group by 1)
           select l.block_id, n.block_name, l.k, l.label, l.series
           from bdl_labels as l semi join s on l.block_id = s.block_id and l.k = s.k
           left join n on l.block_id = n.block_id
           order by 1, 3, 4""",
    ),
    (
        "bdl_totals",
        """select (select count(*) from r2.gold.gus_bdl_series) as series,
                  (select count(distinct block_id) from bdl_slots) as blocks_with_ageish_slot""",
    ),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    for name, sql in STEPS:
        try:
            con.execute(f"create or replace temp table {name} as {sql}")
            rows = con.execute(f"select count(*) from {name}").fetchone()[0]
            path = OUT / f"{name}.csv"
            if name != "dbw_pairs_raw" and name != "bdl_labels":
                con.execute(f"copy {name} to '{path}' (header, delimiter ',')")
                print(f"=== BEGIN {name}", flush=True)
                print(path.read_text(encoding="utf-8"), flush=True)
                print(f"=== END {name}", flush=True)
            head = con.execute(f"select * from {name} limit 10").fetchall()
            annotate("notice", f"p3 slots {name}", {"rows": rows, "head": head})
        except Exception as exc:  # report and continue
            annotate("warning", f"p3 slots {name}", f"{type(exc).__name__}: {str(exc)[:800]}")
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
