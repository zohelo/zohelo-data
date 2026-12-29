{# Gold PoC: one row per time series (measure × geography × breakdown). The breakdown is the key of the source
   combination dimension, breakdown_sk (gold.dim_breakdown, Gold redesign P3 PR 3, #3659: poc_breakdown_sk(),
   macros/poc_keys.sql, from the series' dataset key, poc_breakdown_dataset_key(), and the build stage's breakdown
   text); sex_key stays the build stage's own sex code (source
   totals T become _T). series_key is readable and unchanged: measure|geography|the breakdown text of the build stage
   (poc_series_key(); an unmatched area keeps its source code in the key), so the text lives only inside series_key
   (docs/model.md).
   Incremental per Gold block (macros/poc_incremental.sql): a series belongs to one block (its measure_key starts
   with its source_system, and a source has one block), so grouping by the block too changes no row, and a series
   that two blocks emitted would show as two rows and fail the unique test on series_key instead of being merged
   from one block. Every column is cast to its type: an incremental run reads only the changed blocks, and their
   own column types must not decide the table's (on_schema_change='fail'). frequency and geography_source_code are
   the smallest of the series (a series in two frequency facts, an area matched from two source codes), so two builds
   of the same rows give the same table (#3649); the measures in two frequencies are a warning test
   (tests/dim_series_measure_frequencies.sql). nuts_version says which NUTS versions know the series' area
   (DIM-004), read from gold.bridge_nuts_version; empty for an area that no version knows. #}
{{
    config(
        alias='dim_series',
        materialized='incremental',
        incremental_strategy='gold_blocks',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('poc_dim_series'),
    )
}}
with keyed as (
    select
        {{ poc_series_key() }} as series_key,
        *
    from ({{ poc_observations(is_incremental()) }})
),

per_series as (
    select
        cast(series_key as varchar) as series_key,
        cast(any_value(measure_key) as varchar) as measure_key,
        cast(any_value(geography_key) as varchar) as geography_key,
        cast(any_value(source_system) as varchar) as source_system,
        cast(any_value(block_id) as varchar) as block_id,
        cast(min(frequency) as varchar) as frequency,
        cast(any_value(unit_code) as varchar) as unit_key,
        cast({{ poc_breakdown_sk('any_value') }} as bigint) as breakdown_sk,
        cast(
            case any_value(sex_code) when 'T' then '_T' else coalesce(any_value(sex_code), '_Z') end as varchar
        ) as sex_key,
        cast(any_value(is_total) as boolean) as is_total,
        cast(min(date_key) as date) as first_date,
        cast(max(date_key) as date) as last_date,
        cast(count(*) as bigint) as points,
        cast(min(geography_source_code) as varchar) as geography_source_code,
        cast(gold_block as varchar) as gold_block
    from keyed
    group by series_key, gold_block
),

links as (
    select
        from_code as code,
        from_version as version
    from {{ ref('bridge_nuts_version') }}
    union
    select
        to_code as code,
        to_version as version
    from {{ ref('bridge_nuts_version') }}
),

known as (
    select
        code,
        bool_or(version = '2021') as in_2021,
        bool_or(version = '2024') as in_2024,
        bool_or(version = '2027') as in_2027
    from links
    group by code
),

flags as (
    select
        s.series_key,
        s.gold_block,
        coalesce(k.in_2021, false) as in_2021,
        coalesce(k.in_2024, false) as in_2024,
        coalesce(k.in_2027, false)
        and (not (coalesce(k.in_2021, false) or coalesce(k.in_2024, false)) or s.last_date >= date '2027-01-01')
            as in_2027
    from per_series as s
    left join known as k on s.geography_source_code = k.code
),

named as (
    select
        f.series_key,
        f.gold_block,
        cast(
            case
                when f.in_2021 and f.in_2024 and f.in_2027 then 'NUTS 2021, 2024 and 2027'
                when f.in_2021 and f.in_2024 then 'NUTS 2021 and 2024'
                when f.in_2021 and f.in_2027 then 'NUTS 2021 and 2027'
                when f.in_2024 and f.in_2027 then 'NUTS 2024 and 2027'
                when f.in_2021 then 'NUTS 2021'
                when f.in_2024 then 'NUTS 2024'
                when f.in_2027 then 'NUTS 2027'
            end as varchar
        ) as nuts_version
    from flags as f
)

select
    s.*,
    n.nuts_version
from per_series as s
inner join named as n on s.series_key = n.series_key and s.gold_block = n.gold_block
