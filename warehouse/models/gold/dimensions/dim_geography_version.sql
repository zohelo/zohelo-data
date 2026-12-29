{# Gold: one version per area, kept from build to build. The rows of the last build are in
   prev_geography_version (pre_hook). An area keeps its open version while geography_key, name, level_name and
   teryt_unit_type stay the same. A change starts a new version on the day of the register (valid_from of
   gold.dim_geography, else teryt_state_date, when that is later than the open version's start) and the open version
   ends the day before; when neither day is later, the open version takes the new values and keeps its dates.
   An area with a TERYT code that gold.dim_geography no longer has ends the day before the newest teryt_state_date.
   Every other version stays as it is. The special members _T, _Z, _X and _U have one row each, without dates. #}
{{ config(
    materialized='table',
    pre_hook="{% if load_relation(this) is none %}"
    ~ "create or replace temp table prev_geography_version (area_key varchar, geography_key varchar, "
    ~ "name varchar, level_name varchar, teryt_unit_type varchar, valid_from date, valid_to date, "
    ~ "start_basis varchar, is_current boolean, is_special boolean, is_inferred boolean);"
    ~ "{% else %}"
    ~ "create or replace temp table prev_geography_version as select area_key, geography_key, name, "
    ~ "level_name, teryt_unit_type, valid_from, valid_to, start_basis, is_current, is_special, is_inferred "
    ~ "from {{ this }};"
    ~ "{% endif %}"
) }}
with areas as (
    select
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        gmina_type_code,
        terc_code,
        valid_from,
        teryt_state_date,
        is_special,
        is_inferred
    from {{ ref('poc_dim_geography') }}
),

-- A commune of type 1, 2 or 3 keeps its area with the first six digits of its TERYT code, when its border changes.
areas_keyed as (
    select
        case
            when level_name = 'gmina' and cast(gmina_type_code as varchar) in ('1', '2', '3')
                then 'TERC:' || substr(terc_code, 1, 6)
            else geography_key
        end as area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        valid_from,
        teryt_state_date,
        is_special,
        is_inferred
    from areas
),

open_prev as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        valid_from,
        start_basis,
        is_inferred
    from prev_geography_version
    where is_current and not is_special
),

compared as (
    select
        g.area_key,
        g.geography_key,
        g.name,
        g.level_name,
        g.teryt_unit_type,
        g.valid_from as gold_from,
        g.teryt_state_date,
        g.is_inferred,
        p.valid_from as prev_from,
        p.start_basis as prev_basis,
        p.area_key is not null and (
            g.geography_key is distinct from p.geography_key
            or g.name is distinct from p.name
            or g.level_name is distinct from p.level_name
            or g.teryt_unit_type is distinct from p.teryt_unit_type
        ) as changed
    from areas_keyed as g
    left join open_prev as p on g.area_key = p.area_key
    where not g.is_special
),

decided as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        gold_from,
        teryt_state_date,
        is_inferred,
        prev_from,
        prev_basis,
        case
            when changed and gold_from > prev_from then gold_from
            when changed and teryt_state_date > prev_from then teryt_state_date
        end as moved_from
    from compared
),

kinds as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        gold_from,
        is_inferred,
        prev_from,
        prev_basis,
        moved_from,
        case
            when prev_from is null then 'new'
            when moved_from is not null then 'moved'
            else 'same'
        end as kind
    from decided
),

opened as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        case
            when kind = 'new' then coalesce(gold_from, date '1995-01-01')
            when kind = 'moved' then moved_from
            else prev_from
        end as valid_from,
        cast(null as date) as valid_to,
        case
            when kind = 'new' and gold_from is null then 'not official'
            when kind = 'new' or kind = 'moved' then 'official'
            else prev_basis
        end as start_basis,
        true as is_current,
        false as is_special,
        is_inferred
    from kinds
),

closed as (
    select
        p.area_key,
        p.geography_key,
        p.name,
        p.level_name,
        p.teryt_unit_type,
        p.valid_from,
        k.moved_from - 1 as valid_to,
        p.start_basis,
        false as is_current,
        false as is_special,
        p.is_inferred
    from open_prev as p
    inner join kinds as k on p.area_key = k.area_key
    where k.kind = 'moved'
),

newest as (
    select max(teryt_state_date) as newest_state from areas_keyed
),

gone as (
    select
        p.area_key,
        p.geography_key,
        p.name,
        p.level_name,
        p.teryt_unit_type,
        p.valid_from,
        n.newest_state - 1 as valid_to,
        p.start_basis,
        false as is_current,
        false as is_special,
        p.is_inferred
    from open_prev as p
    cross join newest as n
    where
        p.area_key like 'TERC:%'
        and not exists (
            select 1 from areas_keyed as g
            where g.area_key = p.area_key
        )
),

kept as (
    select
        p.area_key,
        p.geography_key,
        p.name,
        p.level_name,
        p.teryt_unit_type,
        p.valid_from,
        p.valid_to,
        p.start_basis,
        p.is_current,
        p.is_special,
        p.is_inferred
    from prev_geography_version as p
    where not p.is_special and (
        not p.is_current
        or (
            p.area_key not like 'TERC:%'
            and not exists (
                select 1 from areas_keyed as g
                where g.area_key = p.area_key
            )
        )
    )
),

specials as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        cast(null as date) as valid_from,
        cast(null as date) as valid_to,
        cast(null as varchar) as start_basis,
        true as is_current,
        true as is_special,
        is_inferred
    from areas_keyed
    where is_special
),

versions as (
    select * from opened
    union all
    select * from closed
    union all
    select * from gone
    union all
    select * from kept
    union all
    select * from specials
),

keyed as (
    select
        case
            when is_special then area_key
            else area_key || '|' || cast(valid_from as varchar)
        end as geography_version_key,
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
    from versions
)

select
    {{ poc_sk('geography_version', ['k.geography_version_key']) }} as geography_version_sk,
    k.geography_version_key,
    k.area_key,
    k.geography_key,
    k.name,
    k.level_name,
    k.teryt_unit_type,
    k.valid_from,
    k.valid_to,
    k.start_basis,
    k.is_current,
    k.is_special,
    k.is_inferred
from keyed as k
