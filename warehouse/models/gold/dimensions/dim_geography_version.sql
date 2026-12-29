{{ config(materialized='table') }}
{# Gold: one version per area. The first build gives each area its open version, starting at its official
   start in the register, or at 1995-01-01 marked as not official when the register gives no start.
   The special members _T, _Z, _X and _U have one row each, without dates. #}
with areas as (
    select
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        gmina_type_code,
        terc_code,
        valid_from,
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
        is_special,
        is_inferred
    from areas
),

versions as (
    select
        area_key,
        geography_key,
        name,
        level_name,
        teryt_unit_type,
        case when is_special then null when valid_from is null then 'not official' else 'official' end
            as start_basis,
        case when is_special then null else coalesce(valid_from, date '1995-01-01') end as valid_from,
        is_special,
        is_inferred
    from areas_keyed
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
        start_basis,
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
    cast(null as date) as valid_to,
    k.start_basis,
    true as is_current,
    k.is_special,
    k.is_inferred
from keyed as k
