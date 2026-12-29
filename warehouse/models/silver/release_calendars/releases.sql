{# Announced releases of official statistics (topics, docs/topics.md) from bronze.release_calendar_items (newest
   copy of each calendar file): Eurostat euro indicators, GUS kalendarium, ECB statistical and meeting calendars.
   Grain: release_id (md5 of publisher, date, title). The KPIs of a release are in gold.bridge_release_kpi. #}
with items as (
    select
        publisher,
        cast(release_date as date) as release_date,
        release_time,
        title,
        url,
        reference_period,
        dataset_codes,
        tentative = 'true' as tentative,
        raw_sha256,
        md5(publisher || '|' || release_date || '|' || title) as release_id
    from {{ source('release_calendars', 'release_calendar_items') }}
    qualify row_number() over (
        partition by publisher, release_date, title order by ingested_at desc, raw_sha256 asc
    ) = 1
)

select
    release_id,
    publisher,
    release_date,
    release_time,
    title,
    url,
    reference_period,
    dataset_codes,
    tentative,
    raw_sha256
from items
