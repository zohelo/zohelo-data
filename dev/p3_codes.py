"""Read-only probe for #3652 (P3 PR 2): the sex and age code lists of Eurostat, GUS BDL, GUS DBW and the dbt sources,
with how many datasets / series use each code. Deleted before any merge. Output: CSV files in $DEV_OUTPUT_DIR
(artifact) and a summary annotation per part."""

from __future__ import annotations

import os
from pathlib import Path
import traceback

from ingestion.common.report import annotate
from ops.gold_keys import connect

OUT = Path(os.environ.get("DEV_OUTPUT_DIR", "."))
AGE_SEX = r"(wiek|płeć|plec|age|sex)"

PARTS = {
    "eurostat_dims": """
        select dimension_id, concept_id, codelist_agency_id, codelist_id, count(distinct dataset_id) as datasets
        from r2.silver.eurostat_dimensions
        where not is_time and (regexp_matches(lower(dimension_id), 'age|sex') or regexp_matches(lower(concept_id),
              'age|sex'))
        group by all order by datasets desc""",
    "eurostat_codes": """
        with lists as (
            select distinct codelist_agency_id, codelist_id from r2.silver.eurostat_dimensions
            where not is_time and (regexp_matches(lower(dimension_id), 'age|sex')
                                   or regexp_matches(lower(concept_id), 'age|sex'))
        )
        select c.codelist_id, c.code, max(c.name_en) as name_en, max(c.dataset_count) as datasets,
               list(distinct c.codelist_version) as versions
        from r2.silver.eurostat_codes as c
        inner join lists as l on c.agency_id = l.codelist_agency_id and c.codelist_id = l.codelist_id
        group by all order by 1, 2""",
    "bdl_labels": """
        with v as (
            select subgroup_id, variable_id, unnest([n1, n2, n3, n4, n5]) as label,
                   unnest(['n1', 'n2', 'n3', 'n4', 'n5']) as pos
            from r2.silver.bdl_variables
        )
        select label, count(*) as variables, count(distinct subgroup_id) as subgroups, list(distinct pos) as positions
        from v where label is not null group by all order by variables desc""",
    "bdl_series": """
        with c as (select breakdown_json, count(*) as series from r2.gold.gus_bdl_series group by all),
        p as (select unnest(json_keys(breakdown_json)) as k, breakdown_json, series from c)
        select k, json_extract_string(breakdown_json, '$."' || k || '"') as label, sum(series) as series,
               count(*) as combinations
        from p group by all order by series desc""",
    "dbw_dims": """
        with d as (
            select entity_id, cast(right(lower(nazwa_kolumny), 1) as integer) as slot, id_elementu as dimension_id,
                   opis as dimension_label
            from r2.bronze.dbw_dictionary_items where regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$')
        )
        select dimension_id, max(dimension_label) as dimension_label, list(distinct dimension_label)[1:5] as labels,
               count(distinct entity_id) as files
        from d group by all order by files desc""",
    "dbw_positions": f"""
        with d as (
            select entity_id, cast(right(lower(nazwa_kolumny), 1) as integer) as slot, id_elementu as dimension_id,
                   opis as dimension_label
            from r2.bronze.dbw_dictionary_items where regexp_matches(lower(nazwa_kolumny), '^id_wymiar_[1-9]$')
              and regexp_matches(lower(opis), '{AGE_SEX}')
        ),
        p as (
            select entity_id, cast(right(lower(nazwa_kolumny), 1) as integer) as slot, id_elementu as position_id,
                   opis as position_label
            from r2.bronze.dbw_dictionary_items where regexp_matches(lower(nazwa_kolumny), '^id_pozycja_[1-9]$')
        )
        select d.dimension_id, max(d.dimension_label) as dimension_label, p.position_id,
               max(p.position_label) as position_label, list(distinct p.position_label)[1:3] as labels,
               count(distinct p.entity_id) as files
        from d inner join p on d.entity_id = p.entity_id and d.slot = p.slot
        group by d.dimension_id, p.position_id order by 1, 3""",
    "dbt_pairs": """
        with s as (select source_system, block_id, breakdown_json, breakdown_label_json, sex_key
                   from r2.gold.dim_series where breakdown_json is not null and breakdown_json <> '{}'),
        p as (select *, unnest(json_keys(breakdown_json)) as k from s)
        select source_system, k, json_extract_string(breakdown_json, '$."' || k || '"') as code,
               max(json_extract_string(breakdown_label_json, '$."' || k || '"')) as label,
               list(distinct sex_key) as sex_keys, count(*) as series, count(distinct block_id) as blocks
        from p group by all order by 1, 2, 3""",
    "dbt_sex": """
        select source_system, sex_key, count(*) as series from r2.gold.dim_series group by all order by 1, 2""",
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    con = connect()
    con.execute("SET threads = 4")
    for name, sql in PARTS.items():
        try:
            con.execute(f"create or replace temp table t as {sql}")
            rows = con.execute("select count(*) from t").fetchone()[0]
            con.execute(f"copy t to '{OUT / (name + '.csv')}' (header, delimiter ',')")
            head = con.execute("select * from t limit 25").fetchall()
            print(f"=== BEGIN {name}", flush=True)
            print((OUT / (name + ".csv")).read_text(encoding="utf-8"), flush=True)
            print(f"=== END {name}", flush=True)
            annotate("notice", f"p3 codes {name}", {"rows": rows, "head": head})
        except Exception as exc:  # report and continue with the next part
            annotate("warning", f"p3 codes {name}", f"{type(exc).__name__}: {str(exc)[:800]}")
            traceback.print_exc()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
