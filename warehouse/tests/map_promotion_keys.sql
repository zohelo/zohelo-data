-- Promotion maps (Gold redesign P3, #3649; docs/model.md "Source-specific dimensions", rule 5): every row of
-- gold_stage.map_sex and map_age names a member of its seed (sex, age). _X is not a target: it is what a source
-- code without a row becomes, so a row naming it says nothing a missing row would not. An exact row is the only kind
-- that sets the conformed key; a broader, narrower or partial row names the member it relates to, for browsing.
select
    'map_sex' as map,
    m.source_system,
    m.source_dimension,
    m.source_code,
    m.sex_key as conformed_key,
    m.match_type
from {{ ref('map_sex') }} as m
left join {{ ref('sex') }} as s on m.sex_key = s.sex_key
where s.sex_key is null or m.sex_key = '_X'

union all

select
    'map_age' as map,
    m.source_system,
    m.source_dimension,
    m.source_code,
    m.age_key as conformed_key,
    m.match_type
from {{ ref('map_age') }} as m
left join {{ ref('age') }} as a on m.age_key = a.age_key
where a.age_key is null or m.age_key = '_X'
