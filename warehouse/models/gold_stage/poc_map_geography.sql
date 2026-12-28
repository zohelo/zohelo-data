{# The Silver tables read only for a source's own codes are optional (poc_optional_ref): a source before its
   first Bronze load adds no rows here and does not hold back the map and the blocks that read it. The four
   sources that do this (unctad, who, unesco_uis, faostat) call poc_optional_ref in their geography macros;
   ops/repo_check.py pairs those calls with this list, and warehouse/changed.py plans by it. #}
{{ config(
    alias='map_geography',
    meta={'optional_parents': [
        'unctad_fdi_flows_stock', 'unctad_merchandise_trade', 'unctad_services_trade',
        'who_observations', 'unesco_uis_observations', 'faostat_observations',
    ]}
) }}
{# Gold PoC: every source's geography code → the area it means in dim_geography
   (design draft 2: map_geography__<source>, merged into one table). Unmatched codes map to
   '_X' and are counted by the build check. Every source defines poc_geography__<source_system>() in
   warehouse/macros/sources/<source_system>.sql (docs/source-registration.md); the two poc_geography_* calls
   below place them, in name order. #}
with geo as (select * from {{ ref('poc_dim_geography') }}),

{{ poc_geography_ctes() }}
-- Every registered source's CTE, then an empty branch that closes the union (and is all that sqlfluff, which
-- renders no registrations, sees).
mapped as (
    {{ poc_geography_union() }}select
        cast(null as varchar) as source_system,
        cast(null as varchar) as source_code,
        cast(null as varchar) as geography_key
    where false
),

-- Units of BDL (level 2, 5, 6) mean the TERC area their unit id holds, when gold has that area.
bdl_codes as (
    select
        unit_id,
        case level
            when 2 then substr(unit_id, 3, 2)
            when 5 then substr(unit_id, 3, 2) || substr(unit_id, 8, 2)
            when 6 then
                substr(unit_id, 3, 2) || substr(unit_id, 8, 2)
                || substr(unit_id, 10, 2) || substr(unit_id, 12, 1)
        end as terc
    from {{ ref('bdl_units') }}
    where level in (2, 5, 6)
),

bdl_rows as (
    select
        'gus_bdl' as source_system,
        c.unit_id as source_code,
        'TERC:' || c.terc as geography_key
    from bdl_codes as c
    where exists (
        select 1 from geo as g
        where g.geography_key = 'TERC:' || c.terc
    )
),

-- The checked list of voivodeship names (DIM-001). dbt runs in the folder warehouse/, so the path starts there.
area_names as (
    select
        name,
        geography_key
    from read_csv('dimension_rules/area_names.csv', header = true)
),

-- Sources without codes: a voivodeship of the map is written by the name of that area (name_pl or name_en).
area_labels as (
    select
        geography_key,
        lower(name_pl) as label
    from geo
    where geography_key like 'TERC:__' and name_pl is not null
    union all
    select
        geography_key,
        lower(name_en) as label
    from geo
    where geography_key like 'TERC:__' and name_en is not null
),

codeless as (
    select distinct m.source_system
    from mapped as m
    inner join area_labels as l on lower(m.source_code) = l.label and m.geography_key = l.geography_key
),

-- Each name of the list is a further source_code of a source without codes, unless the source has it already.
name_rows as (
    select
        s.source_system,
        a.name as source_code,
        a.geography_key
    from codeless as s
    cross join area_names as a
    where not exists (
        select 1
        from mapped as m
        where m.source_system = s.source_system and lower(m.source_code) = lower(a.name)
    )
),

combined as (
    select * from bdl_rows
    union all
    select * from name_rows
    union all
    select m.* from mapped as m
    where not exists (
        select 1
        from bdl_rows as b
        where b.source_system = m.source_system and b.source_code = m.source_code
    )
)

select
    m.source_system,
    m.source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    g.geography_key is not null as matched
from combined as m
left join geo as g on m.geography_key = g.geography_key and g.geography_key <> '_X'
where m.source_code is not null
qualify row_number() over (partition by m.source_system, m.source_code order by g.geography_key nulls last) = 1
