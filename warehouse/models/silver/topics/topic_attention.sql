{# Public attention per topic and day (topics, docs/topics.md): Wikipedia user views summed over the topic's
   articles (wiki_article rows of seed topic_signal), from silver.wiki_article_views (the newest landed value per
   article and day). Grain: topic_key × day. #}
with articles as (
    select
        topic_key,
        split_part(value, ':', 1) || '.wikipedia' as project,
        replace(substr(value, strpos(value, ':') + 1), ' ', '_') as article
    from {{ ref('topic_signal') }}
    where signal = 'wiki_article'
)

select
    a.topic_key,
    v.day,
    sum(v.views) as views,
    count(*) as articles,
    string_agg(v.project || ':' || v.article, ';' order by v.project, v.article) as article_list,
    min(v.raw_sha256) as raw_sha256
from {{ ref('wiki_article_views') }} as v
inner join articles as a on v.project = a.project and v.article = a.article
group by a.topic_key, v.day
