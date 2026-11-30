-- ceidg: every snapshot has all 102 area x status answers (Poland and 16 voivodeships x all statuses and five), and
-- each area's all-status count is above 0 (Dev trial of #3283: Poland 6.4 million, the smallest voivodeship above
-- 90,000). A read cut short or a voivodeship the API stopped recognising fails here instead of thinning Gold. One
-- test per Silver model (it reads only this model); no rows at all is the source before its first load, not a fault.
select
    'answers in snapshot ' || snapshot_date as problem,
    count(*) as found
from {{ ref('ceidg_entry_counts') }}
group by snapshot_date
having count(*) <> 102
union all
select
    'area total not above 0: ' || area_code || ' ' || snapshot_date as problem,
    1 as found
from {{ ref('ceidg_entry_counts') }}
where status_code = '_T' and entries <= 0
