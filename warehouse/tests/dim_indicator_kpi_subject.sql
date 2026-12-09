-- Gold redesign P4 (#3665 choice 1): all measures of one KPI sit in one subject area, so a KPI of the semantic layer
-- reads one subject fact per frequency. A row returned: a KPI (kpi_keys of gold.dim_indicator) whose measures have
-- two or more subject areas, '_U' (no indicator_subject row) counted as one of them; give the measures rows that
-- name the KPI's group (warehouse/seed_rows/indicator_subject/<source_system>.csv), or move the KPI.
with kpi_measures as (
    select
        unnest(string_split(trim(kpi_keys, '|'), '|')) as kpi_key,
        measure_key,
        subject_area
    from {{ ref('poc_dim_indicator') }}
    where not is_special and kpi_keys is not null
)

select
    kpi_key,
    count(distinct subject_area) as subject_areas,
    list(distinct subject_area order by subject_area) as subjects,
    list(measure_key || ' → ' || subject_area order by measure_key)[1:10] as first_measures
from kpi_measures
group by kpi_key
having count(distinct subject_area) > 1
