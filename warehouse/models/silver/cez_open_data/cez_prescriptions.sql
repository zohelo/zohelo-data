{# Centrum e-Zdrowia, pharmaceutical prescriptions issued in pharmacies (register PLS-037; bronze.cez_open_data_rows,
   newest file of each entity): one row per published value, typed, names as published (trimmed). Two entities:
   rx_voivodeship_monthly (by voivodeship, month and fulfilment status: area_code = the voivodeship name in capitals
   as published, _BRAK_DANYCH = no voivodeship recorded; status_code Wystawiona = issued and not dispensed,
   Zrealizowana = dispensed, Częściowo zrealizowana = partly dispensed) and rx_atc_monthly (by ATC code and month,
   Poland: area_code PL, atc_code as published, 3 characters; one row a month has an empty ATC field, kept as
   _EMPTY: prescriptions without an ATC code, Dev trial 46514274831). Grain: entity x area_code x status_code x
   atc_code x period_start. value_status: 'ok'; 'suppressed_lt5' for the publisher's "<5" (1 to 4, not published;
   value NULL, never 0); any other text is 'unparsed' and fails the accepted_values test. #}
with newest as (
    select *
    from {{ source('cez_open_data', 'cez_open_data_rows') }}
    where entity in ('rx_voivodeship_monthly', 'rx_atc_monthly')
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

unioned as (
    select
        entity,
        'rx_voivodeship' as measure_code,
        make_date(cast(trim(col_1) as integer), cast(trim(col_2) as integer), 1) as period_start,
        upper(trim(col_3)) as area_code,
        trim(col_3) as area_name,
        trim(col_4) as status_code,
        cast(null as varchar) as atc_code,
        trim(col_5) as value_text,
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from newest
    where entity = 'rx_voivodeship_monthly'
    union all
    select
        entity,
        'rx_atc' as measure_code,
        make_date(cast(trim(col_2) as integer), cast(trim(col_3) as integer), 1) as period_start,
        'PL' as area_code,
        'Polska' as area_name,
        cast(null as varchar) as status_code,
        coalesce(nullif(trim(col_1), ''), '_EMPTY') as atc_code,
        trim(col_4) as value_text,
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from newest
    where entity = 'rx_atc_monthly'
)

select
    entity,
    measure_code,
    period_start,
    strftime(period_start, '%Y-%m') as period_label,
    area_code,
    area_name,
    status_code,
    atc_code,
    case when regexp_full_match(value_text, '[0-9]+') then cast(value_text as bigint) end as value,
    value_text,
    case
        when value_text = '<5' then 'suppressed_lt5'
        when not regexp_full_match(value_text, '[0-9]+') then 'unparsed'
        else 'ok'
    end as value_status,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from unioned
