-- gdelt_daily: every point is a day (timestamp at midnight, so one point a day and no day taken from a finer
-- timeline), every value is a number (the API has no marker for a missing value: text that is not a number is a
-- change of the format), every volraw point has its norm and no tone point has one, and no day lies after the newest
-- landing. Reads only this model; no rows at all is the source before its first load. Returns one row per failed rule.
with d as (
    select * from {{ ref('gdelt_daily') }}
)

select 'timestamp not a day: ' || date_text as problem
from d
where not regexp_full_match(date_text, '[0-9]{8}T000000Z')
union all
select 'value not a number: ' || coalesce(value_text, 'NULL') || ' (' || entity || ' ' || date_text || ')'
from d
where value is null or isnan(value) or isinf(value)
union all
select 'volraw point without norm: ' || entity || ' ' || date_text
from d
where mode = 'volraw' and norm is null
union all
select 'tone point with norm: ' || entity || ' ' || date_text
from d
where mode = 'tone' and norm is not null
union all
select 'negative article count: ' || entity || ' ' || date_text
from d
where mode = 'volraw' and (value < 0 or norm < 0)
union all
select 'day after the run: ' || entity || ' ' || date_text
from d
where day > current_date + 1
