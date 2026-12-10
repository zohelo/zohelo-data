{{ config(alias='bridge_kpi_measure') }}
{# Gold redesign P1 (O55, #3609): the KPI × measure bridge. One row per KPI and activated measure whose
   kpi_measure.csv pattern matches (same source, LIKE), with the units of the KPI layer: a KPI is normalised
   only here, by pure scale (D33); the facts keep value and unit as published. Several patterns of one KPI
   matching one measure give one row: the best priority, then the pattern text.
   target unit: kpi_measure.csv unit_key of that row, else the KPI's unit. source unit: the unit_map.csv row of
   the measure's unit code with the longest matching measure_key_pattern (empty = every measure). ratio is
   set only when both units are known and share a base; `unit` is the target when ratio is set, else the
   published unit code (the label rule of D33). The same rule as poc_measure_units(), which it replaces in P1.
   indicator_sk (Gold redesign P4, #3665 choice 9): poc_sk of the measure, the key of gold.dim_indicator and of the
   subject facts' rows (computed, never joined), so the bridge joins a fact by key. #}
with patterns as (
    select
        km.kpi_key,
        km.source_system,
        km.measure_key_pattern,
        km.definition,
        km.priority,
        coalesce(km.unit_key, k.unit_key) as target_unit_key
    from {{ ref('kpi_measure') }} as km
    inner join {{ ref('kpi') }} as k on km.kpi_key = k.kpi_key
    inner join {{ ref('unit') }} as ku on k.unit_key = ku.unit_key
),

matched as (
    select
        p.kpi_key,
        m.measure_key,
        p.source_system,
        p.definition,
        p.measure_key_pattern,
        p.priority,
        p.target_unit_key,
        m.unit_key as unit_code
    from patterns as p
    inner join {{ ref('poc_dim_measure') }} as m
        on p.source_system = m.source_system and m.activated and m.measure_key like p.measure_key_pattern
    qualify row_number() over (
        partition by p.kpi_key, m.measure_key order by p.priority, p.measure_key_pattern
    ) = 1
),

units as (
    select
        mt.*,
        src.unit_key as source_unit_key,
        su.base_unit_key as source_base_unit_key,
        tu.base_unit_key as target_base_unit_key,
        case
            when su.base_unit_key = tu.base_unit_key then cast(su.factor as double) / cast(tu.factor as double)
        end as ratio
    from matched as mt
    left join lateral (
        select arg_max(um.unit_key, length(coalesce(um.measure_key_pattern, ''))) as unit_key
        from {{ ref('unit_map') }} as um
        where
            um.source_system = mt.source_system
            and um.unit_code = mt.unit_code
            and mt.measure_key like coalesce(nullif(um.measure_key_pattern, ''), '%')
    ) as src on true
    left join {{ ref('unit') }} as su on src.unit_key = su.unit_key
    left join {{ ref('unit') }} as tu on mt.target_unit_key = tu.unit_key
)

select
    kpi_key,
    measure_key,
    {{ poc_sk('indicator', ['measure_key']) }} as indicator_sk,
    source_system,
    definition,
    measure_key_pattern,
    priority,
    unit_code,
    source_unit_key,
    source_base_unit_key,
    target_unit_key,
    target_base_unit_key,
    ratio,
    case when ratio is null then unit_code else target_unit_key end as unit
from units
