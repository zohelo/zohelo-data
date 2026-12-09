-- Seed age (Gold redesign P3, #3649): two classes with the same unit and bounds would be one class under two keys.
-- age_key_bounds.sql derives the key from the bounds; this test names the pair when that test alone would not.
select
    age_unit,
    age_from,
    age_to,
    list(age_key order by age_key) as age_keys
from {{ ref('age') }}
where age_key not in ('_T', '_Z', '_U', '_X')
group by age_unit, age_from, age_to
having count(*) > 1
