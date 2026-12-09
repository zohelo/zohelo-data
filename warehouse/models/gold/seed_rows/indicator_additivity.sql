-- Declared additivity of measures (Gold redesign P2, #3633 item 8): source_system, a LIKE pattern on measure_key
-- (empty = every measure of the source), additivity (additive | semi_additive_time | non_additive | unknown) and the
-- evidence for it. gold.dim_indicator takes the longest matching pattern of the measure's source (test
-- indicator_additivity_pattern_ties), as gold.bridge_kpi_measure does with unit_map; a measure no row matches gets
-- non_additive from a rate unit, else unknown.
-- A code list kept as rows in warehouse/seed_rows/indicator_additivity/*.csv, one file per source
-- (docs/source-registration.md, D36); _shared.csv holds the header only. Read as text. Built into gold like the
-- other lists kept as rows per source (warehouse/seed_rows.py and ops/repo_check.py `seed files` expect the model
-- in models/gold/seed_rows/).
{{ config(meta={'seed_rows': 'indicator_additivity'}) }}

select
    source_system,
    measure_key_pattern,
    additivity,
    evidence
from read_csv(
    '{{ invocation_args_dict["project_dir"] }}/seed_rows/indicator_additivity/*.csv',
    header = true, all_varchar = true, union_by_name = true, delim = ',', quote = '"', escape = '"'
)
