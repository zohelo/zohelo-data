{# Centrum e-Zdrowia, outpatient consultations for acute respiratory infections (register PLS-039, dane.gov.pl dataset
   3413; bronze.cez_ari_rows, newest file): one row per ISO week x age group x powiat, both published counts as
   columns, typed, codes as published. Grain: period_label (rok_tydzien) x age_group x area_code.
   - week_start: the Monday of the ISO week rok_tydzien 'YYYY-WW' (D35: a W date is the ISO week's Monday);
     season and season_week (sezon, tydzien_sezonu) as published.
   - area_code: teryt_pow, the 4-digit TERYT powiat code; the file of 16 Sep 2024 drops the leading zero ('201'),
     so a code of 3 digits is left-padded to 4; any other shape stays as published and fails the completeness test.
   - age_group: grupa_wiekowa; a spreadsheet turned two labels of the 2024 file into dates, mapped back by this
     explicit list only: '05.wrz' (5 September) = '5-9', 'paź.14' (October 14) = '10-14'. Any other label stays as
     published and fails the accepted_values test. age_group_published keeps the text.
   - ari_events (lb_zdarzen_med_ari: medical events reported for ARI, the report's outpatient consultations) and
     all_events (lb_zdarzen_med: all medical events), counts as published; published zeros are kept. *_status is 'ok'
     for an integer; any other text (the source has no marker) is 'unparsed' with no value, never 0, and fails the
     accepted_values test. A cell the file lacks (6 of 731,880 in the file of 16 Sep 2024, presumably no medical event
     at all: the file has no cell with 0 events) has no row here; it is never filled with 0. #}
with newest as (
    select *
    from {{ source('cez_ari', 'cez_ari_rows') }}
    where entity = 'ari_powiat_weekly'
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

typed as (
    select
        entity,
        cast(trim(sezon) as integer) as season,
        cast(trim(tydzien_sezonu) as integer) as season_week,
        trim(rok_tydzien) as period_label,
        trim(grupa_wiekowa) as age_group_published,
        trim(teryt_pow) as area_code_published,
        trim(lb_zdarzen_med_ari) as ari_events_text,
        trim(lb_zdarzen_med) as all_events_text,
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from newest
)

select
    entity,
    'W' as frequency,
    season,
    season_week,
    period_label,
    case
        when regexp_full_match(period_label, '[0-9]{4}-[0-9]{2}')
            then
                make_date(cast(left(period_label, 4) as integer), 1, 4)
                - cast(isodow(make_date(cast(left(period_label, 4) as integer), 1, 4)) - 1 as integer)
                + (cast(right(period_label, 2) as integer) - 1) * 7
    end as week_start,
    case age_group_published
        when '05.wrz' then '5-9'
        when 'paź.14' then '10-14'
        else age_group_published
    end as age_group,
    age_group_published,
    case
        when regexp_full_match(area_code_published, '[0-9]{3,4}') then lpad(area_code_published, 4, '0')
        else area_code_published
    end as area_code,
    area_code_published,
    case when regexp_full_match(ari_events_text, '[0-9]+') then cast(ari_events_text as bigint) end as ari_events,
    ari_events_text,
    case when regexp_full_match(ari_events_text, '[0-9]+') then 'ok' else 'unparsed' end as ari_events_status,
    case when regexp_full_match(all_events_text, '[0-9]+') then cast(all_events_text as bigint) end as all_events,
    all_events_text,
    case when regexp_full_match(all_events_text, '[0-9]+') then 'ok' else 'unparsed' end as all_events_status,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from typed
