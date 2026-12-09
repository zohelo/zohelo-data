-- Promotion map of the conformed dimension sex (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions",
-- rule 5): one row per source code of a sex breakdown, keyed by source_system, source_dimension (the breakdown's
-- dimension id: Eurostat `sex`, a GUS DBW dimension id, a dbt source's breakdown key; GUS BDL, whose label positions
-- have no id, `<subgroup>:n<k>`) and source_code (the code as the breakdown holds it), with the conformed sex_key,
-- match_type (exact | broader | narrower | partial: how the source code relates to the member) and the evidence.
-- Only exact rows put the conformed key on the combination dimension (P3 PR 3 and PR 4); a source code without a
-- row is _X (not mapped). Kept as rows in warehouse/seed_rows/map_sex/<source_system>.csv (D36); _shared.csv holds the
-- header only. Read as text into gold_stage (ops/repo_check.py `seed files` accepts the reader in
-- models/gold_stage/seed_rows/).
{{ config(meta={'seed_rows': 'map_sex'}) }}

select
    source_system,
    source_dimension,
    source_code,
    sex_key,
    match_type,
    evidence
from read_csv(
    '{{ invocation_args_dict["project_dir"] }}/seed_rows/map_sex/*.csv',
    header = true, all_varchar = true, union_by_name = true, delim = ',', quote = '"', escape = '"'
)
