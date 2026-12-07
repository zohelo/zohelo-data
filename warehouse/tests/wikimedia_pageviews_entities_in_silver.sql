-- wikimedia_pageviews: every entity in Bronze (bronze.wiki_pageviews) yields Silver rows in wiki_article_views. A file
-- the Silver model no longer reads would otherwise drop the series silently; returns the entity missing.
with bronze_entities as (
    select distinct entity
    from {{ source('wikimedia_pageviews', 'wiki_pageviews') }}
),

silver_entities as (
    select distinct entity from {{ ref('wiki_article_views') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
