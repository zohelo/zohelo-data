{{ config(materialized='table', pre_hook="{{ keep_area_version_before() }}") }}
{# Gold: one row per area and version (DIM-002). An area is a commune of TERYT type 1, 2 or 3 ('TERC:' and the first
   six digits, so a town and a village of one commune keep one key), else its geography_key. The rows before this
   build are copied to area_version_before by the pre_hook. A change of geography, name, level or unit type ends the
   open version the day before the new one starts; the new one starts at the register's valid_from when that is later,
   else at its teryt_state_date when that is later, else the open version takes the new values and keeps its dates.
   An area of TERYT that the register no longer has ends the day before the newest teryt_state_date. The special
   members have one row each and no dates. #}
with areas as (
    select
        case
            when level_name = 'gmina' and gmina_type_code in ('1', '2', '3')
                then 'TERC:' || substr(geography_key, 6, 6)
            else geography_key
        end as area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        teryt_state_date,
        valid_from,
        is_special
    from {{ ref('poc_dim_geography') }}
),

cur_areas as (select * from areas where not is_special),

newest as (select max(teryt_state_date) as state from cur_areas),

open_before as (
    select * from area_version_before where not is_special and valid_to is null
),

closed_before as (
    select * from area_version_before where not is_special and valid_to is not null
),

compared as (
    select
        o.area_key,
        o.geography_key,
        o.name,
        o.level_name,
        o.teryt_unit_type,
        o.valid_from,
        o.start_basis,
        c.geography_key as now_geography_key,
        c.name as now_name,
        c.level_name as now_level_name,
        c.teryt_unit_type as now_teryt_unit_type,
        n.state as newest_state,
        case
            when c.geography_key is null and o.area_key like 'TERC:%' then 'gone'
            when c.geography_key is null then 'kept'
            when c.geography_key is distinct from o.geography_key
                or c.name is distinct from o.name
                or c.level_name is distinct from o.level_name
                or c.teryt_unit_type is distinct from o.teryt_unit_type then 'changed'
            else 'kept'
        end as decision,
        case
            when c.valid_from > o.valid_from then c.valid_from
            when c.teryt_state_date > o.valid_from then c.teryt_state_date
            else o.valid_from
        end as new_from
    from open_before as o
    left join cur_areas as c on c.area_key = o.area_key
    cross join newest as n
),

judged as (
    select
        *,
        decision = 'changed' and new_from = valid_from as is_in_place,
        decision = 'changed' and new_from > valid_from as is_split
    from compared
),

open_out as (
    select
        area_key,
        case when is_in_place then now_geography_key else geography_key end as geography_key,
        case when is_in_place then now_name else name end as name,
        case when is_in_place then now_level_name else level_name end as level_name,
        case when is_in_place then now_teryt_unit_type else teryt_unit_type end as teryt_unit_type,
        valid_from,
        case
            when decision = 'gone' then newest_state - 1
            when is_split then new_from - 1
        end as valid_to,
        start_basis
    from judged
),

new_versions as (
    select
        area_key,
        now_geography_key as geography_key,
        now_name as name,
        now_level_name as level_name,
        now_teryt_unit_type as teryt_unit_type,
        new_from as valid_from,
        cast(null as date) as valid_to,
        'official' as start_basis
    from judged
    where is_split
    union all
    select
        c.area_key,
        c.geography_key,
        c.name,
        c.level_name,
        c.teryt_unit_type,
        coalesce(c.valid_from, date '1995-01-01') as valid_from,
        cast(null as date) as valid_to,
        case when c.valid_from is null then 'not official' else 'official' end as start_basis
    from cur_areas as c
    where not exists (select 1 from open_before as o where o.area_key = c.area_key)
),

areas_out as (
    select
        area_key, geography_key, name, level_name, teryt_unit_type, valid_from, valid_to, start_basis
    from closed_before
    union all
    select
        area_key, geography_key, name, level_name, teryt_unit_type, valid_from, valid_to, start_basis
    from open_out
    union all
    select
        area_key, geography_key, name, level_name, teryt_unit_type, valid_from, valid_to, start_basis
    from new_versions
),

versions as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        valid_from,
        valid_to,
        start_basis,
        valid_to is null as is_current,
        false as is_special,
        false as is_inferred
    from areas_out
    union all
    select
        geography_key as area_key,
        geography_key,
        name,
        level_name,
        cast(null as varchar) as teryt_unit_type,
        cast(null as date) as valid_from,
        cast(null as date) as valid_to,
        cast(null as varchar) as start_basis,
        true as is_current,
        true as is_special,
        false as is_inferred
    from areas
    where is_special
),

keyed as (
    select
        *,
        case
            when is_special then area_key
            else area_key || '|' || cast(valid_from as varchar)
        end as geography_version_key
    from versions
)

select
    {{ poc_sk('geography_version', ['geography_version_key']) }} as geography_version_sk,
    geography_version_key,
    area_key,
    geography_key,
    name,
    level_name,
    teryt_unit_type,
    valid_from,
    valid_to,
    start_basis,
    is_current,
    is_special,
    is_inferred
from keyed
order by geography_version_key
