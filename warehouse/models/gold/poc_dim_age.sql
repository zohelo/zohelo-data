{{ config(alias='dim_age') }}
{# Gold: age (Gold redesign P3, #3649), one row per age_key of the seed warehouse/seeds/age.csv: an age class as the
   half-open interval [age_from, age_to) in age_unit (Y years, M months, D days), age_to null when open-ended, with a
   CL_AGE-style key derived from the bounds (Y15T64, Y_LT15, Y_GE65, Y15; tests/age_key_bounds.sql). Classes overlap
   (Y15T64 and Y15T24 are both members), so a total over ages comes only from _T, never from summing classes. age_sk
   is the surrogate key (poc_sk, macros/poc_keys.sql). Special members (is_special): '_T' (all ages), '_Z' (no age
   dimension), '_U' (age unknown) and '_X' (the source has an age slot but its code has no exact row in map_age).
   An inferred row (is_inferred, names and bounds null) for each age_key of gold_stage.map_age that the seed does not
   list; none is expected (tests/map_promotion_keys.sql). #}
with seeded as (
    select
        age_key,
        name_en,
        name_pl,
        age_from,
        age_to,
        age_unit,
        sort as sort_order,
        false as is_inferred
    from {{ ref('age') }}
),

inferred as (
    select distinct
        m.age_key,
        null as name_en,
        null as name_pl,
        cast(null as integer) as age_from,
        cast(null as integer) as age_to,
        null as age_unit,
        null as sort_order,
        true as is_inferred
    from {{ ref('map_age') }} as m
    left join seeded as s on m.age_key = s.age_key
    where m.age_key is not null and s.age_key is null
),

members as (
    select * from seeded
    union all
    select * from inferred
)

select
    age_key,
    name_en,
    name_pl,
    age_from,
    age_to,
    age_unit,
    sort_order,
    {{ poc_sk('age', ['age_key']) }} as age_sk,
    age_key in ('_T', '_Z', '_U', '_X') as is_special,
    is_inferred
from members
