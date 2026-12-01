-- Step of the GUS DBW Gold build: the block's territorial dimension and its positions as areas. DBW has no
-- territorial codes: a position is an id with a name ("POLSKA", "DOLNOŚLĄSKIE", "REGION DOLNOŚLĄSKIE",
-- "MAKROREGION POŁUDNIOWY", "PODREGION KRAKOWSKI", "Powiat bielski"). The territorial dimension is the
-- dimension slot with the most positions named like Polish areas (then the largest share of them, then the
-- first slot): a slot of countries that only holds "Polska" loses to the slot of the reporting area. The
-- rule reads the block's own dictionary only, so a changed geography map changes keys, never the slot.
--   geography_source_code = <NAME IN UPPER CASE> #<position id>: the id keeps same-name areas apart (two
--     powiaty are "Powiat bielski"); gold.map_geography (`geo_map`) is looked up by this whole code first
--     (seed dbw_area: a unit whose name is not one unit, D46), then by the name;
--   geography_key through the map: Poland, voivodeships (TERC), NUTS macroregions, regions, subregions and
--     powiaty (TERC); other names (gminas, towns, districts, countries) are _X with the code kept;
--   is_twin: a NUTS region or macroregion that is one voivodeship ("REGION DOLNOŚLĄSKIE", "MAKROREGION
--     WOJEWÓDZTWO MAZOWIECKIE") and therefore maps to the voivodeship's key (gold_gus_dbw_twins.sql).
with positions as (
    select
        cast(right(column_name, 1) as integer) as slot,
        try_cast(element_id as bigint) as position_id,
        coalesce(upper(trim(label)), '') as name
    from labels
    where regexp_matches(column_name, '^id_pozycja_[1-9]$')
),

slots as (
    select
        slot,
        count(*) as positions,
        count(*) filter (
            where
            name in (
                'POLSKA', 'DOLNOŚLĄSKIE', 'KUJAWSKO-POMORSKIE', 'LUBELSKIE', 'LUBUSKIE', 'ŁÓDZKIE', 'MAŁOPOLSKIE',
                'MAZOWIECKIE', 'OPOLSKIE', 'PODKARPACKIE', 'PODLASKIE', 'POMORSKIE', 'ŚLĄSKIE', 'ŚWIĘTOKRZYSKIE',
                'WARMIŃSKO-MAZURSKIE', 'WIELKOPOLSKIE', 'ZACHODNIOPOMORSKIE'
            )
            or regexp_matches(name, '^(MAKROREGION|REGION|PODREGION|POWIAT) ')
        ) as area_positions
    from positions
    where position_id is not null
    group by slot
),

territory as (
    select slot
    from slots
    where area_positions > 0
    order by area_positions desc, area_positions / positions desc, slot asc
    limit 1
),

mapped as (  -- a name the map lists twice with one key is one mapping; with two keys it stays two rows,
    -- repeats the block's rows and rejects the block (gold_geography.sql: geography_keys > 1)
    select distinct
        source_code,
        geography_key
    from geo_map
),

coded as (
    select
        p.slot,
        p.position_id,
        p.name,
        p.name || ' #' || cast(p.position_id as varchar) as geography_source_code
    from positions as p
    inner join territory as t on p.slot = t.slot
    where p.position_id is not null
),

keyed as (
    select
        c.slot,
        c.position_id,
        c.name,
        c.geography_source_code,
        coalesce(by_id.geography_key, by_name.geography_key, '_X') as geography_key
    from coded as c
    left join mapped as by_id on c.geography_source_code = by_id.source_code
    left join mapped as by_name on c.name = by_name.source_code
)

select
    slot,
    position_id,
    geography_source_code,
    geography_key,
    regexp_matches(name, '^(REGION|MAKROREGION) ')
    and regexp_matches(geography_key, '^TERC:[0-9]{2}$') as is_twin
from keyed
