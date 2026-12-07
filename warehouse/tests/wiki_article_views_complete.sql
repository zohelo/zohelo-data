-- wiki_article_views: views are non-negative integers as published, every article belongs to one Bronze entity (so
-- the newest-copy rule, by project x article x day, picks between copies of one file and never between two articles),
-- and no day lies after the newest landing. Reads only this model; no rows at all is the source before its first
-- load. Returns one row per failed rule.
with v as (
    select * from {{ ref('wiki_article_views') }}
)

select 'negative views: ' || project || ':' || article || ' ' || cast(day as varchar) as problem
from v
where views < 0
union all
select 'article in several entities: ' || project || ':' || article
from v
group by project, article
having count(distinct entity) > 1
union all
select 'day after the run: ' || project || ':' || article || ' ' || cast(day as varchar)
from v
where day > current_date + 1
