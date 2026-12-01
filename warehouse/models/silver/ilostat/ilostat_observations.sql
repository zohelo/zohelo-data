{# ILOSTAT indicators (bulk indicator files, one entity per indicator and frequency): one row per series
   and period of the newest Landing copy of each entity, typed. Dimensions are taken by name from
   series_dimensions (ref_area ISO 3166-1 alpha-3 or an ILO aggregate X01…, source = survey type and id,
   indicator, sex SEX_T/M/F/O, classif1/classif2 e.g. AGE_YTHADULT_Y15-24); frequency from the entity suffix;
   time as published (2025, 2025Q2, 2025M07). Values in the indicator's unit (rates in per cent); obs_status
   and notes as published. National (reported) series only: ILO modelled estimates are other indicators.

   Incremental per entity (#2832, decision D44, macros/poc_incremental.sql `silver_units`): every row comes from
   its entity's newest copy only, so an entity is a unit that can be replaced alone. In the changed-only build
   an incremental run reads the rows of the entities whose newest Bronze copy (max ingested_at, two columns) is not
   the copy the table holds, and the strategy replaces those entities in one commit. A full refresh (code changed,
   no build properties, table missing, position deletes, file growth, or any build that is not the changed-only
   plan) rebuilds every entity, as the table model did; it is also what removes an entity whose Bronze rows are all
   gone. Every column is cast to its type, so a run that reads some entities cannot change a column type. #}
{{
    config(
        materialized='incremental',
        incremental_strategy='silver_units',
        unique_key='entity',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('ilostat_observations'),
    )
}}
with source_rows as (
    select *
    from {{ source('ilostat', 'ilostat_observations') }}
    where {{ poc_changed_units('entity', source('ilostat', 'ilostat_observations')) }}
    qualify row_number() over (partition by raw_sha256, source_row_number order by ingested_at) = 1
),

newest as (
    select
        *,
        string_split(series_dimensions, ',') as dims,
        string_split(series_key, '.') as codes,
        string_split(attribute_names, ',') as attrs,
        string_split(attribute_values, '|') as attr_values
    from source_rows
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
)

select
    cast(entity as varchar) as entity,
    cast(dataflow as varchar) as indicator,
    cast(upper(right(entity, 1)) as varchar) as freq,
    cast(codes[list_position(dims, 'ref_area')] as varchar) as ref_area,
    cast(codes[list_position(dims, 'source')] as varchar) as source_code,
    cast(codes[list_position(dims, 'sex')] as varchar) as sex,
    cast(nullif(codes[list_position(dims, 'classif1')], '') as varchar) as classif1,
    cast(nullif(codes[list_position(dims, 'classif2')], '') as varchar) as classif2,
    cast(series_key as varchar) as series_key,
    cast(time_period as varchar) as time_period,
    cast(try_cast(nullif(obs_value, '') as double) as double) as obs_value,
    cast(nullif(attr_values[list_position(attrs, 'obs_status')], '') as varchar) as obs_status,
    cast(nullif(attr_values[list_position(attrs, 'note_classif')], '') as varchar) as note_classif,
    cast(nullif(attr_values[list_position(attrs, 'note_indicator')], '') as varchar) as note_indicator,
    cast(nullif(attr_values[list_position(attrs, 'note_source')], '') as varchar) as note_source,
    cast(raw_sha256 as varchar) as raw_sha256,
    cast(source_version as varchar) as source_version,
    cast(ingested_at as timestamptz) as ingested_at
from newest
