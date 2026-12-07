{# GDELT DOC 2.0 API timelines as published, one row per topic query, mode and day (register CD-030; topics layer,
   docs/topics.md), from bronze.gdelt_timeline (every landed copy; copies overlap, so the newest landed copy of a
   point wins, ties by the file's SHA-256). mode volraw: value = articles matching the query that day, norm = all
   articles GDELT monitored that day; mode tone: value = their average tone. A point is identified by its full
   timestamp, so a response with more than one point a day fails the unique test instead of one point being taken.
   last_point_of_file: the point is the newest of the file it came from, the day that was still being counted when the
   file was landed (a later copy of the same day was higher in 4 of 5 cases, Dev probe 47755797708; earlier days
   repeated exactly). source_country = the `sourcecountry:` filter of the topic's query in seed topic_signal (a FIPS
   10-4 code). Values as published; text that is not a number has no value (value_text keeps it), never 0. Read by
   silver.topic_volume (the heat score's signals) and by the per-block Gold load
   (warehouse/entity/gold_gdelt_build.sql). #}
with points as (
    select
        entity,
        topic_key,
        mode,
        series,
        date_text,
        value_text,
        norm_text,
        source_version,
        raw_sha256,
        date_text = max(date_text) over (partition by raw_sha256) as last_point_of_file
    from {{ source('gdelt', 'gdelt_timeline') }}
    qualify row_number() over (
        partition by topic_key, mode, date_text order by ingested_at desc, raw_sha256 asc
    ) = 1
),

queries as (
    select
        topic_key,
        upper(nullif(regexp_extract(value, 'sourcecountry:([A-Za-z]+)', 1), '')) as source_country
    from {{ ref('topic_signal') }}
    where signal = 'gdelt_query'
)

select
    p.entity,
    p.topic_key,
    p.mode,
    p.series,
    strptime(left(p.date_text, 8), '%Y%m%d')::date as day,
    p.date_text,
    try_cast(p.value_text as double) as value,
    try_cast(p.norm_text as double) as norm,
    p.value_text,
    p.last_point_of_file,
    q.source_country,
    p.source_version,
    p.raw_sha256
from points as p
left join queries as q on p.topic_key = q.topic_key
