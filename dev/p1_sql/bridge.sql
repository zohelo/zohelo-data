

with patterns as (
    select
        km.kpi_key,
        km.source_system,
        km.measure_key_pattern,
        km.definition,
        km.priority,
        coalesce(km.unit_key, k.unit_key) as target_unit_key
    from "r2"."gold"."kpi_measure" as km
    inner join "r2"."gold"."kpi" as k on km.kpi_key = k.kpi_key
    inner join "r2"."gold"."unit" as ku on k.unit_key = ku.unit_key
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
    inner join "r2"."gold"."dim_measure" as m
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
        from "r2"."gold"."unit_map" as um
        where
            um.source_system = mt.source_system
            and um.unit_code = mt.unit_code
            and mt.measure_key like coalesce(nullif(um.measure_key_pattern, ''), '%')
    ) as src on true
    left join "r2"."gold"."unit" as su on src.unit_key = su.unit_key
    left join "r2"."gold"."unit" as tu on mt.target_unit_key = tu.unit_key
)

select
    kpi_key,
    measure_key,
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