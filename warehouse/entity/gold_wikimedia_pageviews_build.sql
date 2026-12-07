-- Gold build stage of the Wikimedia pageviews (register CD-025, topics layer O32), by rule (docs/gold-coverage.md):
-- every article × day of silver.wiki_article_views in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The curated
-- fact_* tables take no attention signal, so this source has no poc_build stage and no KPI (docs/sources/
-- wikimedia_pageviews.md "Gold by rule"). Relation `silver`: the data files of silver.wiki_article_views.
--   measure_key = wikimedia_pageviews:wiki_article_views:page_views:user@D: daily views by users (agent `user`, all
--                 access), the only series the API is asked for; one frequency (D)
--   breakdown   = {"project", "article"}: the Wikipedia (pl or en) and the title as the API returns it; no total over
--                 articles is derived (is_total false): the topic sums of silver.topic_attention are the topics
--                 layer's own calculation, not a published figure
--   geography   = none (_Z): an article's readers are counted worldwide, not by area
--   value       = the views as published (D33); a published 0 is kept
--   date_key    = the day; period_label the ISO date
--   status      = `ok`: the API has no flags
-- Not loaded: nothing. A day the API does not list has no Silver row and no Gold row; nothing is 0-filled.
select
    'wikimedia_pageviews' as source_system,
    'wiki_article_views' as block_id,
    'Wikimedia: daily user views of the Wikipedia articles of the topics layer' as block_name,
    'wikimedia_pageviews:wiki_article_views:page_views:user@D' as measure_key,
    'Wikipedia article views by users, daily (Wikimedia pageviews API)' as measure_name,
    'user' as measure_codes,
    'page_views' as unit_code,
    'page views' as unit_name,
    cast(null as varchar) as geography_source_code,
    '_Z' as geography_key,
    'D' as frequency,
    s.day as date_key,
    cast(s.day as varchar) as period_label,
    cast(to_json({ 'project': s.project, 'article': s.article }) as varchar) as breakdown_json,
    cast(to_json({ 'project': s.project, 'article': replace(s.article, '_', ' ') }) as varchar)
        as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(s.views as double) as value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
where s.views is not null
