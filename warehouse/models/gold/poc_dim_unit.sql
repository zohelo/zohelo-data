{{ config(alias='dim_unit') }}
{# Gold: units of measure as the sources name them (unit_key = the source's own code, as published), with
   the conformed unit of warehouse/seeds/unit_map.csv (decision D33; it replaced a hand-written case).
   A code maps through the unit_map rows of its sources without a measure_key_pattern; a code whose
   meaning depends on the measure (WDI "as named", BDL "-") or that has no row stays as published:
   conformed_unit_key is null, conformed_unit repeats the source's name and `mapped` is false.
   unit_sk is the surrogate key of the Gold redesign (poc_sk, macros/poc_keys.sql). Special members (is_special): '_Z'
   (not applicable) and '_U' (unknown); a source code '_Z' or '_U' is the special member, not a unit of its own. A total
   over units is never valid (D33), so there is no '_T'. No inferred members: every unit code of the facts is a row.
   common_unit_key and common_factor name the common unit of the conformed unit and the factor to multiply by (DIM-06);
   both are empty for an index, a price base, source currency and a unit with no conformed unit. is_listed is false
   when unit_map has no row for a source and code of the unit. #}
with used as (
    select
        source_system,
        unit_code,
        any_value(unit_name) as unit_name
    from ({{ poc_observations() }})
    where unit_code not in ('_Z', '_U')  -- the special members are added below
    group by source_system, unit_code
),

listed as (
    select distinct
        source_system,
        unit_code
    from {{ ref('unit_map') }}
),

common as (
    select
        unit_key,
        base_unit_key,
        cast(factor as double) as factor
    from {{ ref('unit') }}
    where
        base_unit_key != 'ncu'
        and not starts_with(base_unit_key, 'ncu_')
        and not starts_with(base_unit_key, 'index_')
        and not regexp_matches(base_unit_key, '_[0-9]{4}_')
),

mapped as (
    select
        u.unit_code,
        any_value(u.unit_name) as unit_name,
        list(distinct u.source_system order by u.source_system) as sources,
        list(distinct m.unit_key order by m.unit_key) filter (where m.unit_key is not null) as conformed_unit_keys,
        bool_and(l.unit_code is not null) as is_listed
    from used as u
    left join {{ ref('unit_map') }} as m
        on
            u.source_system = m.source_system
            and u.unit_code = m.unit_code
            and coalesce(m.measure_key_pattern, '') = ''
    left join listed as l
        on
            u.source_system = l.source_system
            and u.unit_code = l.unit_code
    group by u.unit_code
)

select
    unit_key,
    unit_name,
    conformed_unit_key,
    conformed_unit,
    mapped,
    sources,
    {{ poc_sk('unit', ['unit_key']) }} as unit_sk,
    is_special,
    false as is_inferred,
    common_unit_key,
    common_factor,
    is_listed
from (
    select
        m.unit_code as unit_key,
        m.unit_name,
        case when len(m.conformed_unit_keys) = 1 then m.conformed_unit_keys[1] end as conformed_unit_key,
        case when len(m.conformed_unit_keys) = 1 then c.name_en else m.unit_name end as conformed_unit,
        coalesce(len(m.conformed_unit_keys) = 1, false) as mapped,
        m.sources,
        false as is_special,
        case when len(m.conformed_unit_keys) = 1 then k.base_unit_key end as common_unit_key,
        case when len(m.conformed_unit_keys) = 1 then k.factor end as common_factor,
        m.is_listed
    from mapped as m
    left join {{ ref('unit') }} as c on m.conformed_unit_keys[1] = c.unit_key
    left join common as k on m.conformed_unit_keys[1] = k.unit_key
    union all
    select
        '_Z' as unit_key,
        'Not applicable' as unit_name,
        '_Z' as conformed_unit_key,
        'not applicable' as conformed_unit,
        true as mapped,
        [] as sources,
        true as is_special,
        null as common_unit_key,
        null as common_factor,
        true as is_listed
    union all
    select
        '_U' as unit_key,
        'Unknown' as unit_name,
        '_U' as conformed_unit_key,
        'unknown' as conformed_unit,
        true as mapped,
        [] as sources,
        true as is_special,
        null as common_unit_key,
        null as common_factor,
        true as is_listed
) as members
