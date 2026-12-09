-- Gold redesign P4 (#3668 acceptance): a measure of a published KPI has a subject area, so the KPI's subject fact
-- holds all its values. A row returned: an activated measure of gold.dim_indicator whose kpi_keys name a published
-- KPI (gold.kpi status) and whose subject_area is '_U' (no indicator_subject row of its source matches it).
with published as (
    select kpi_key
    from {{ ref('kpi') }}
    where status = 'published'
)

select
    i.measure_key,
    i.source_system,
    i.kpi_keys
from {{ ref('poc_dim_indicator') }} as i
where
    not i.is_special
    and i.subject_area = '_U'
    and exists (
        select 1 from published as p
        where list_contains(string_split(trim(i.kpi_keys, '|'), '|'), p.kpi_key)
    )
