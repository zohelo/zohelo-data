{# Daily user views per Wikipedia article as the pageviews REST API publishes them (register CD-025; topics layer,
   docs/topics.md), from bronze.wiki_pageviews (every landed copy; copies overlap, so the newest landed copy of an
   article and day wins, ties by the file's SHA-256). One row per project × article × day; views as published (a day
   the API does not list has no row, never 0). Read by silver.topic_attention (the topic sums of the heat score) and
   by the per-block Gold load (warehouse/entity/gold_wikimedia_pageviews_build.sql). #}
select
    entity,
    project,
    article,
    strptime(day, '%Y%m%d')::date as day,
    views,
    source_version,
    raw_sha256
from {{ source('wikimedia_pageviews', 'wiki_pageviews') }}
qualify row_number() over (partition by project, article, day order by ingested_at desc, raw_sha256 asc) = 1
