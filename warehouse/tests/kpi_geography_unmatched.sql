-- KPI values of the curated feed (the Gold build stages less GUS's unplaced periods, frequency X: the rows
-- warehouse/facts.py writes as the `curated:` blocks of the subject facts; P4 PR 7, #3665): the total-series
-- observations of a published KPI's measures (gold.bridge_kpi_measure) that gold.publish leaves out because their area
-- is unmatched (`_X`, #2307). A warning, not a failure: the build annotation lists the count, and gold.build_check
-- names the source codes (unmatched_sample) to map or accept.
{{ config(severity='warn') }}

with members as (
    select distinct
        b.kpi_key,
        b.measure_key
    from {{ ref('bridge_kpi_measure') }} as b
    inner join {{ ref('kpi') }} as k on b.kpi_key = k.kpi_key
    where k.status = 'published'
),

facts as (
    select
        {{ poc_series_key() }} as series_key,
        measure_key,
        source_system,
        geography_key,
        date_key
    from ({{ poc_observations() }}) as observations
    where frequency <> 'X' and geography_key = '_X'
)

select
    m.kpi_key,
    f.source_system,
    f.measure_key,
    f.series_key,
    f.date_key
from facts as f
inner join members as m on f.measure_key = m.measure_key
inner join {{ ref('poc_dim_series') }} as s on f.series_key = s.series_key
where s.is_total and f.geography_key = '_X'
