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
        "dbw_dims",
        """select id_elementu as dim, max(opis) as dim_label from r2.bronze.dbw_dictionary_items
           where regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$')
             and regexp_matches(lower(opis), 'wiek|płeć|wieku')
           group by 1""",
    ),
    (
        "dbw_pairs_raw",
        """with e as (
               select block_id,
                      unnest(map_entries(json_transform(breakdown_json, '"MAP(VARCHAR, VARCHAR)"')), recursive := true)
               from r2.gold.gus_dbw_series
           )
           select e.block_id, e.key as dim, e.value as pos, count(*) as series
           from e semi join dbw_dims as d on e.key = d.dim
           group by all""",
    ),
    (
        "dbw_pos_labels",
        """select id_elementu as pos, max(opis) as pos_label from r2.bronze.dbw_dictionary_items
           where regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$')
             and id_elementu in (select distinct pos from dbw_pairs_raw)
           group by 1""",
    ),
    (
        "dbw_pairs",
        """select p.dim, d.dim_label, p.pos, l.pos_label, sum(p.series) as series, count(distinct p.block_id) as blocks
           from dbw_pairs_raw as p left join dbw_dims as d on p.dim = d.dim
           left join dbw_pos_labels as l on p.pos = l.pos
           group by all order by 1, 3""",
    ),
    (
        "dbw_multi_age",
        """select block_id, list(distinct p.dim order by p.dim) as dims, list(distinct d.dim_label) as labels
           from dbw_pairs_raw as p join dbw_dims as d on p.dim = d.dim
           where regexp_matches(lower(d.dim_label), 'wiek')
           group by 1 having count(distinct p.dim) > 1 order by 1""",
    ),
    (
        "dbw_totals",
        """select (select count(*) from r2.gold.gus_dbw_series) as series,
                  (select sum(series) from dbw_pairs_raw as p join dbw_dims as d on p.dim = d.dim
                   where regexp_matches(lower(d.dim_label), 'wiek')) as age_slot_series""",
    ),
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
        f"""with s as (select distinct block_id, k from bdl_labels where regexp_matches(lower(label), '{AGEISH}')),
           n as (select block_id, any_value(block_name) as block_name from r2.gold.coverage
                 where source_system = 'gus_bdl' group by 1)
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
