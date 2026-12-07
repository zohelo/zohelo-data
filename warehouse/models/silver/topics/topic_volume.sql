{# News volume and tone per topic and day (topics, docs/topics.md) from silver.gdelt_daily (GDELT DOC 2.0 API
   timelines, the newest landed value per topic, mode and day). volume = matching articles, monitored = all
   articles GDELT monitored that day, volume_share = volume / monitored (the normalised volume used by the heat
   score), tone = average tone (negative = negative coverage). Grain: topic_key × day. #}
select
    topic_key,
    day,
    max(case when mode = 'volraw' then value end) as volume,
    max(case when mode = 'volraw' then norm end) as monitored,
    max(case when mode = 'volraw' then value end) / nullif(max(case when mode = 'volraw' then norm end), 0)
        as volume_share,
    max(case when mode = 'tone' then value end) as tone,
    min(raw_sha256) as raw_sha256
from {{ ref('gdelt_daily') }}
group by topic_key, day
