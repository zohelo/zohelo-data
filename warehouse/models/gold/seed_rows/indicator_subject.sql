-- Subject-area assignment of measures (Gold redesign P4, #3665 choice 1): source_system, a LIKE pattern on
-- measure_key (empty = every measure of the source), the domain_key of seeds/domain.csv (a group or subgroup row,
-- whose subject_area is the measure's subject area) and the evidence for it. gold.dim_indicator takes the longest
-- matching pattern of the measure's source (test indicator_subject_pattern_ties: a tie fails the build), as it does
-- with indicator_additivity; a measure no row matches gets subject area '_U' and stays out of every subject fact.
-- A code list kept as rows in warehouse/seed_rows/indicator_subject/*.csv, one file per source
-- (docs/source-registration.md, D36); _shared.csv holds the header only. Read as text. Built into gold like the
-- other lists kept as rows per source (warehouse/seed_rows.py and ops/repo_check.py `seed files` expect the model
-- in models/gold/seed_rows/).
{{ config(meta={'seed_rows': 'indicator_subject'}) }}

select
    source_system,
    measure_key_pattern,
    domain_key,
    evidence
from read_csv(
    '{{ invocation_args_dict["project_dir"] }}/seed_rows/indicator_subject/*.csv',
    header = true, all_varchar = true, union_by_name = true, delim = ',', quote = '"', escape = '"'
)
