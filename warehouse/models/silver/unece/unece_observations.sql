{# UNECE Statistical Database, economic statistics (PXWeb tables as JSON-stat): one row per table, series and
   period of the newest Landing copy of each table (or table part <table>__p<value code>; a table
   whose shape changed between whole and parts keeps only the newer shape), typed. Variable value codes
   are kept as published in dimensions_json (variable → code) and resolved to their labels from
   bronze.unece_codes in labels_json; the area is the Country or Country/Region variable (UN M49 numeric
   codes, e.g. 616 Poland, and UNECE aggregates such as E27 = European Union-27). time_period is the
   published period label (1990, 2025Q2, 2025M07). Values as published in the table's measurement unit.

   Incremental per table (#2833, decision D44, macros/poc_incremental.sql `silver_units`): the unit is table_id,
   not the entity, because the choice between the whole and the part shape of a table (current_shape) spans its
   entities. Every row comes from its table's newest copies only, so a table can be replaced alone: in the
   changed-only build an incremental run reads the rows of the tables whose newest Bronze copy (max ingested_at
   over the table's entities, two columns read) is not the copy the model holds, and the strategy replaces those
   tables in one commit. A full refresh (code changed, no build properties, table missing, position deletes, file
   growth, or any build that is not the changed-only plan) rebuilds every table, as the table model did; it is
   also what removes a table whose Bronze rows are all gone. Every column is cast to its type, so a run that reads
   some tables cannot change a column type. #}
{{
    config(
        materialized='incremental',
        incremental_strategy='silver_units',
        unique_key='table_id',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('unece_observations'),
    )
}}
{%- set bronze_tables -%}
    (select split_part(entity, '__p', 1) as table_id, ingested_at from {{ source('unece', 'unece_observations') }})
{%- endset %}
with source_rows as (
    select *
    from (
        select
            *,
            split_part(entity, '__p', 1) as table_id
        from {{ source('unece', 'unece_observations') }}
    ) as copies
    where {{ poc_changed_units('table_id', bronze_tables) }}
    qualify row_number() over (partition by raw_sha256, source_row_number order by ingested_at) = 1
),

newest as (
    select
        *,
        entity like '%\_\_p%' escape '\' as is_part,
        string_split(series_dimensions, ',') as dims,
        string_split(series_key, '|') as codes
    from source_rows
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

current_shape as (  -- a table landed whole or in parts: the newer shape wins, the other's copies are dropped
    select
        table_id,
        arg_max(is_part, ingested_at) as is_part
    from newest
    group by 1
),

codes as (
    select
        raw_sha256,
        dimension,
        code,
        any_value(label) as label
    from {{ source('unece', 'unece_codes') }}
    group by all
),

current_rows as (
    select n.*
    from newest as n
    inner join current_shape as c on n.table_id = c.table_id and n.is_part = c.is_part
),

exploded as (  -- one row per cell and variable
    select
        n.*,
        d.i
    from current_rows as n, unnest(range(1, len(n.dims) + 1)) as d (i)
),

cells as (
    select
        e.entity,
        e.table_id,
        e.dataflow,
        e.series_key,
        e.time_period,
        e.obs_value,
        e.attribute_values,
        e.source_row_number,
        e.raw_sha256,
        e.source_version,
        e.ingested_at,
        e.dims,
        e.codes,
        list(c.label order by e.i) as labels
    from exploded as e
    left join codes as c on e.raw_sha256 = c.raw_sha256 and c.dimension = e.dims[e.i] and c.code = e.codes[e.i]
    group by all
)

select
    cast(entity as varchar) as entity,
    cast(table_id as varchar) as table_id,
    cast(dataflow as varchar) as table_title,
    cast(series_key as varchar) as series_key,
    cast(
        coalesce(codes[list_position(dims, 'Country')], codes[list_position(dims, 'Country/Region')]) as varchar
    ) as area_code,
    cast(
        coalesce(labels[list_position(dims, 'Country')], labels[list_position(dims, 'Country/Region')]) as varchar
    ) as area_name,
    cast(to_json(map_from_entries(list_zip(dims, codes))) as varchar) as dimensions_json,
    cast(to_json(map_from_entries(list_zip(dims, labels))) as varchar) as labels_json,
    cast(time_period as varchar) as time_period,
    cast(try_cast(obs_value as double) as double) as obs_value,
    cast(nullif(attribute_values, '') as varchar) as obs_status,
    cast(source_row_number as bigint) as source_row_number,
    cast(raw_sha256 as varchar) as raw_sha256,
    cast(source_version as varchar) as source_version,
    cast(ingested_at as timestamptz) as ingested_at
from cells
