{{ config(alias='dim_sex') }}
{# Gold: sex (SDMX CL_SEX), one row per sex_key of the seed warehouse/seeds/sex.csv, the conformed breakdown key of
   gold.dim_series (sex_key). sex_sk is the surrogate key of the Gold redesign (poc_sk, macros/poc_keys.sql). Special
   members (is_special): '_T' (total), '_Z' (not applicable), '_U' (unknown) and '_X' (not mapped: the source has a sex
   slot but its code has no exact row in gold_stage.map_sex; Gold redesign P3, #3649), all four rows of the seed;
   '_O' (other) is a member like 'F' and 'M'. An inferred row (is_inferred, names null) for each sex_key of dim_series
   that the seed does not list; none is expected (dim_series.sex_key has a relationships test to the seed). #}
with seeded as (
    select
        sex_key,
        name_en,
        name_pl,
        sort as sort_order,
        false as is_inferred
    from {{ ref('sex') }}
),

inferred as (
    select distinct
        d.sex_key,
        null as name_en,
        null as name_pl,
        null as sort_order,
        true as is_inferred
    from {{ ref('poc_dim_series') }} as d
    left join seeded as s on d.sex_key = s.sex_key
    where d.sex_key is not null and s.sex_key is null
),

members as (
    select * from seeded
    union all
    select * from inferred
)

select
    sex_key,
    name_en,
    name_pl,
    sort_order,
    {{ poc_sk('sex', ['sex_key']) }} as sex_sk,
    sex_key in ('_T', '_Z', '_U', '_X') as is_special,
    is_inferred
from members
