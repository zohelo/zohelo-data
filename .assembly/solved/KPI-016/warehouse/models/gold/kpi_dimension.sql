{{ config(alias='kpi_dimension', schema=var('meta_schema', 'meta')) }}
{# Catalogue: the dimensions each KPI offers, one row per KPI × dimension × measure; from bridge_kpi_measure,
   measure_dimensions and dim_measure. #}
select
    b.kpi_key,
    md.dimension as dimension_key,
    b.measure_key,
    b.source_system,
    md.members,
    md.member_count,
    md.has_unmatched,
    m.first_date,
    m.last_date
from {{ ref('bridge_kpi_measure') }} as b
inner join {{ ref('poc_measure_dimensions') }} as md on b.measure_key = md.measure_key
inner join {{ ref('poc_dim_measure') }} as m on b.measure_key = m.measure_key
