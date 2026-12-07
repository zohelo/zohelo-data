-- Gold build stage of the GDELT DOC 2.0 API timelines (register CD-030, topics layer O32), by rule
-- (docs/gold-coverage.md): every point of silver.gdelt_daily in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. The curated
-- fact_* tables take no attention signal, so this source has no poc_build stage and no KPI (docs/sources/gdelt.md
-- "Gold by rule"). Relation `silver`: the data files of silver.gdelt_daily (topic query × mode × day).
--   measure_key = gdelt:gdelt_daily:news_articles:volraw@D  articles matching the topic's query that day (mode
--                 timelinevolraw, value)
--                 gdelt:gdelt_daily:gdelt_tone:tone@D        their average tone (mode timelinetone)
--                 one frequency (D)
--   breakdown   = {"topic"}: the topic of seed topic_signal whose query was asked (one query per topic); no total
--                 over topics (is_total false): queries overlap, a sum counts an article twice
--   geography   = the query's sourcecountry filter (FIPS 10-4, Silver source_country): PL is Poland; any other code,
--                 or none, stays _X with the code kept (no FIPS map exists in Gold)
--   value       = as published (D33); a published 0 article count is kept
--   date_key    = the day; period_label the ISO date
--   status      = `ok`: the API has no flags
-- Not loaded: a point that is the newest of its file (Silver last_point_of_file: the day was still being counted when
-- the file was landed; a later copy was higher in 4 of 5 cases, Dev probe 47755797708; the next file replaces it and
-- the day loads then); the norm of volraw points (all articles GDELT monitored that day: one total of GDELT, returned
-- with every query, not a series of the topic; Silver keeps it and silver.topic_volume uses it); a tone point unless
-- the same topic and day has a loaded article count above 0. GDELT prints tone 0 on a day the query matched no
-- article (an average of no article is no value, not a neutral tone), and the volraw file of that day is often
-- missing (GDELT refuses runner addresses, so one mode lands without the other: 201 such tone points in Dev trial
-- 47756146264), so the tone needs positive evidence of articles, not only the absence of a zero count.
-- Text that is not a number fails tests/gdelt_daily_complete.sql before Gold; nothing is 0-filled.
with with_articles as (
    select distinct
        topic_key,
        day
    from silver
    where mode = 'volraw' and value > 0 and not last_point_of_file
)

select
    'gdelt' as source_system,
    'gdelt_daily' as block_id,
    'GDELT: news articles and their average tone per topic query and day' as block_name,
    case s.mode
        when 'volraw' then 'gdelt:gdelt_daily:news_articles:volraw@D'
        when 'tone' then 'gdelt:gdelt_daily:gdelt_tone:tone@D'
    end as measure_key,
    case s.mode
        when 'volraw' then 'News articles matching the topic query, daily (GDELT DOC 2.0)'
        when 'tone' then 'Average tone of the news articles matching the topic query, daily (GDELT DOC 2.0)'
    end as measure_name,
    s.mode as measure_codes,
    case s.mode when 'volraw' then 'news_articles' when 'tone' then 'gdelt_tone' end as unit_code,
    case s.mode when 'volraw' then 'news articles' when 'tone' then 'GDELT tone score' end as unit_name,
    'sourcecountry:' || coalesce(s.source_country, '') as geography_source_code,
    case when s.source_country = 'PL' then 'PL' else '_X' end as geography_key,
    'D' as frequency,
    s.day as date_key,
    cast(s.day as varchar) as period_label,
    cast(to_json({ 'topic': s.topic_key }) as varchar) as breakdown_json,
    cast(to_json({ 'topic': s.topic_key }) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    s.value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from silver as s
where
    not s.last_point_of_file
    and s.value is not null
    and not isnan(s.value)
    and not isinf(s.value)
    and (
        s.mode = 'volraw'
        or exists (select 1 from with_articles as a where a.topic_key = s.topic_key and a.day = s.day)
    )
