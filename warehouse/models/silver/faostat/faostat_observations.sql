{# FAOSTAT domain observations (bulk "All Data (Normalized)" zips, one entity per domain: emissions_totals = GT,
   land_use = RL): one row per area, item, element, year and source of the newest Landing copy of each entity,
   typed. Codes as published: area_code is FAO's area code (countries and FAO aggregates such as 5000 World),
   area_code_m49 the UN M49 code without FAO's leading apostrophe; item and element codes with their labels;
   source_code/source only in domains that have them (GT: e.g. 3050 FAO TIER 1), else null. Value in the
   published unit (kt, 1000 ha, %); flag as published (A official, E estimated, I imputed, ...). is_projection:
   the year is after the year of the file's own version (Last-Modified), so the value cannot be an observation
   (GT carries projected years to 2050 for some items). Rows of superseded copies are not kept; a duplicated row
   fails the unique test instead of being dropped.

   Incremental per entity (#2815, decision D44, macros/poc_incremental.sql `silver_units`): every row comes from
   its entity's newest copy only, so a domain file is a unit that can be replaced alone. In the changed-only build
   an incremental run reads the rows of the entities whose newest Bronze copy (max ingested_at, two columns read)
   is not the copy the table holds, and the strategy replaces those entities in one commit: a new RL file rewrites
   RL's rows only, not GT's. A full refresh (code changed, no build properties, table missing, position deletes,
   file growth, or any build that is not the changed-only plan) rebuilds both entities, as the table model did; it
   is also what removes an entity whose Bronze rows are all gone. Every column is cast to its type, so a run that
   reads one entity cannot change a column type. #}
{{
    config(
        materialized='incremental',
        incremental_strategy='silver_units',
        unique_key='entity',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('faostat_observations'),
    )
}}
with newest as (
    select *
    from {{ source('faostat', 'faostat_observations') }}
    where {{ poc_changed_units('entity', source('faostat', 'faostat_observations')) }}
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
)

select
    cast(entity as varchar) as entity,
    cast(try_cast(area_code as integer) as integer) as area_code,
    cast(nullif(ltrim(area_code_m49, ''''), '') as varchar) as area_code_m49,
    cast(area as varchar) as area,
    cast(item_code as varchar) as item_code,
    cast(item as varchar) as item,
    cast(element_code as varchar) as element_code,
    cast(element as varchar) as element,
    cast(try_cast(year as integer) as integer) as year,
    cast(coalesce(try_cast(year as integer) > try_cast(left(source_version, 4) as integer), false) as boolean)
        as is_projection,
    cast(year_code as varchar) as year_code,
    cast(coalesce(source_code, '_Z') as varchar) as source_code,
    cast(source as varchar) as source,
    cast(unit as varchar) as unit,
    cast(try_cast(nullif(value, '') as double) as double) as value,
    cast(nullif(flag, '') as varchar) as flag,
    cast(nullif(note, '') as varchar) as note,
    cast(raw_sha256 as varchar) as raw_sha256,
    cast(source_version as varchar) as source_version,
    cast(ingested_at as timestamptz) as ingested_at,
    cast(source_row_number as bigint) as source_row_number
from newest
