-- Gold redesign P4 (#3670, review of #3669): a KPI's measures sit in the subject area of the KPI's own subgroup_key
-- (gold.kpi -> seed domain subject_area), not only in one subject area together (dim_indicator_kpi_subject.sql). It
-- catches a KPI whose measures all fall to a source-wide indicator_subject row of another subject. A row returned: a
-- measure of gold.dim_indicator with a subject area ('_U' is the warn test dim_indicator_subject_unassigned.sql) that
-- differs from the subject area of a KPI its kpi_keys name; give the measure a row naming the KPI's group
-- (warehouse/seed_rows/indicator_subject/<source_system>.csv), or move the KPI.
with kpi_measures as (
    select
        unnest(string_split(trim(kpi_keys, '|'), '|')) as kpi_key,
        measure_key,
        source_system,
        subject_area
    from {{ ref('poc_dim_indicator') }}
    where not is_special and kpi_keys is not null and subject_area <> '_U'
)

select
    km.kpi_key,
    k.subgroup_key,
    d.subject_area as kpi_subject_area,
    km.measure_key,
    km.source_system,
    km.subject_area as measure_subject_area
from kpi_measures as km
inner join {{ ref('kpi') }} as k on km.kpi_key = k.kpi_key
left join {{ ref('domain') }} as d on k.subgroup_key = d.domain_key
where km.subject_area is distinct from d.subject_area
