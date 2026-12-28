{{ config(alias='topic_daily') }}
{# Topic heat per day (docs/topics.md, Heat score): one row per topic × day for the last history_days up to the
   run day (Warsaw). Signals: news = matched headlines weighted by pattern weight (0 on days the feeds ran with no
   match), volume = GDELT share of the monitored articles, attention = Wikipedia views. Each signal's share of all
   that day (news: of all headlines, volume: as published, attention: of all views) is compared with the topic's own
   usual share of the trailing baseline_days (sums of the topic over sums of all; volume: mean; with mad_floor and
   min_baseline_days). z_news, z_volume, z_attention say how many times the usual share the share is (1 is the usual
   level). heat = weighted mean of the available z-scores (missing signals drop out and the weights are rescaled).
   release (release.day on the release day of a main KPI, release.day_before the day before) is a column only.
   Settings: warehouse.yaml `topics:`. Sources: gold.topic_matches, silver.topic_volume, silver.topic_attention,
   silver.releases (official calendars), seeds release_calendar (manual fallback), kpi_v2_map, topic_kpi,
   news_headlines. #}
{%- set w = topics_setting('weights') or {} -%}
{%- set b = topics_setting('baseline_days') -%}
{%- set min_days = topics_setting('min_baseline_days') -%}
{%- set floor_value = topics_setting('mad_floor') -%}
{%- set per_volume = topics_setting('volume_per') -%}
with days as (
    select cast(d as date) as day
    from generate_series(
        {{ topics_as_of() }} - {{ topics_setting('history_days') }}, {{ topics_as_of() }}, interval 1 day
    ) as g (d)
),

grid as (
    select
        t.topic_key,
        d.day
    from {{ ref('topic') }} as t
    cross join days as d
),

news_start as (
    select min(cast(timezone('Europe/Warsaw', first_seen_at) as date)) as day
    from {{ ref('news_headlines') }}
),

news as (
    select
        topic_key,
        day,
        count(*) as headlines,
        sum(weight) as news
    from {{ ref('topic_matches') }}
    group by topic_key, day
),

headline_days as (
    select
        cast(timezone('Europe/Warsaw', published_at) as date) as day,
        count(*) as total
    from {{ ref('news_headlines') }}
    group by day
),

attention_days as (
    select
        day,
        sum(views) as views_all
    from {{ ref('topic_attention') }}
    group by day
),

release_kpis as (
    select distinct
        m.v2_key as kpi_key,
        cast(timezone('Europe/Warsaw', cast(r.release_at as timestamptz)) as date) as day
    from {{ ref('release_calendar') }} as r
    inner join {{ ref('kpi_v2_map') }} as m on r.kpi_key = m.concept_key
    union
    select
        trim(k.kpi_key) as kpi_key,
        r.release_date as day
    from {{ ref('releases') }} as r
    cross join unnest(string_split(r.kpi_keys, ';')) as k (kpi_key)
    where r.kpi_keys != ''
),

release_days as (
    select distinct
        k.topic_key,
        r.day
    from release_kpis as r
    inner join {{ ref('topic_kpi') }} as k on r.kpi_key = k.kpi_key and k.role = 'main'
),

signals as (
    select
        g.topic_key,
        g.day,
        coalesce(n.headlines, 0) as headlines,
        case when g.day >= s.day then coalesce(n.news, 0) end as news,
        h.total as headlines_all,
        v.volume_share,
        v.volume_share * {{ per_volume }} as volume,
        a.views as attention,
        t.views_all as attention_all,
        v.tone,
        case
            when
                exists (
                    select 1 from release_days as r
                    where r.topic_key = g.topic_key and r.day = g.day
                )
                then {{ topics_setting('release.day') }}
            when
                exists (
                    select 1 from release_days as r
                    where r.topic_key = g.topic_key and r.day = g.day + 1
                )
                then {{ topics_setting('release.day_before') }}
            else 0
        end as release
    from grid as g
    cross join news_start as s
    left join news as n on g.topic_key = n.topic_key and g.day = n.day
    left join headline_days as h on g.day = h.day
    left join {{ ref('topic_volume') }} as v on g.topic_key = v.topic_key and g.day = v.day
    left join {{ ref('topic_attention') }} as a on g.topic_key = a.topic_key and g.day = a.day
    left join attention_days as t on g.day = t.day
),

shares as (
    select
        *,
        news / headlines_all as share_news,
        volume_share as share_volume,
        cast(attention as double) / attention_all as share_attention
    from signals
),

baselines as (
    select
        *,
        sum(case when share_news is not null then news end) over baseline_window as news_sum,
        sum(case when share_news is not null then headlines_all end) over baseline_window as news_all_sum,
        count(share_news) over baseline_window as news_n,
        avg(share_volume) over baseline_window as volume_mean,
        count(share_volume) over baseline_window as volume_n,
        sum(case when share_attention is not null then attention end) over baseline_window as attention_sum,
        sum(
            case when share_attention is not null then attention_all end
        ) over baseline_window as attention_all_sum,
        count(share_attention) over baseline_window as attention_n
    from shares
    window baseline_window as (partition by topic_key order by day rows between {{ b }} preceding and 1 preceding)
),

scores as (
    select
        *,
        case
            when news_n >= {{ min_days }}
                then share_news / (greatest(news_sum, {{ floor_value }}) / news_all_sum)
        end as z_news,
        case
            when volume_n >= {{ min_days }}
                then share_volume / greatest(volume_mean, {{ floor_value }} / {{ per_volume }})
        end as z_volume,
        case
            when attention_n >= {{ min_days }}
                then share_attention / (greatest(attention_sum, {{ floor_value }}) / attention_all_sum)
        end as z_attention
    from baselines
)

select
    topic_key,
    day,
    headlines,
    news,
    volume,
    attention,
    tone,
    share_news,
    share_volume,
    share_attention,
    z_news,
    z_volume,
    z_attention,
    release,
    (
        coalesce({{ w.news }} * z_news, 0) + coalesce({{ w.volume }} * z_volume, 0)
        + coalesce({{ w.attention }} * z_attention, 0)
    )
    / nullif(
        case when z_news is null then 0 else {{ w.news }} end
        + case when z_volume is null then 0 else {{ w.volume }} end
        + case when z_attention is null then 0 else {{ w.attention }} end,
        0
    ) as heat
from scores
