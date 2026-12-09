{{ config(severity='warn') }}
-- Promotion maps (Gold redesign P3, #3649): two codes of one source dimension that map exact to the same member
-- (Eurostat's Y0 and Y_LT1, Y_LE4 and Y_LT5: synonyms in one code list). Allowed, since a dataset uses one of them;
-- listed so the combination dimension (P3 PR 3 and PR 4) can check that no dataset holds both.
with exact as (
    select 'map_sex' as map, source_system, source_dimension, source_code, sex_key as conformed_key
    from {{ ref('map_sex') }}
    where match_type = 'exact'
    union all
    select 'map_age' as map, source_system, source_dimension, source_code, age_key as conformed_key
    from {{ ref('map_age') }}
    where match_type = 'exact'
)

select
    map,
    source_system,
    source_dimension,
    conformed_key,
    list(source_code order by source_code) as source_codes
from exact
group by map, source_system, source_dimension, conformed_key
having count(*) > 1
