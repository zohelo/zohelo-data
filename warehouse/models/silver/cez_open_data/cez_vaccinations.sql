{# Centrum e-Zdrowia, vaccinations in pharmacies (registers PLS-036; bronze.cez_open_data_rows, newest file of each
   entity): one row per published value, typed, names as published (trimmed). Three entities:
   covid_powiat_daily (persons vaccinated against COVID-19 in pharmacies by powiat and day: measure covid_persons,
   area_code = the 4-digit TERYT powiat code as published), flu_voivodeship_daily (persons vaccinated against influenza
   in pharmacies by voivodeship and day: flu_persons, area_code = the voivodeship name in capitals as published) and
   vaccination_staff_annual (vaccinations and vaccinating staff by staff type and provider type per year, Poland:
   covid_vaccinations, flu_vaccinations, covid_staff, flu_staff). Grain: entity x measure_code x area_code x
   staff_type x provider_type x period_start.
   value_status: 'ok'; 'suppressed_lt5' for the publisher's "<5" (a count from 1 to 4, not published; value NULL,
   never 0); 'partial_year' for a staff-table year that is not over at the file's Last-Modified (2023 in the file of
   28 Mar 2023); any other text is 'unparsed' and fails the accepted_values test. Values stay as published; Gold loads
   only 'ok'. #}
with newest as (
    select *
    from {{ source('cez_open_data', 'cez_open_data_rows') }}
    where entity in ('covid_powiat_daily', 'flu_voivodeship_daily', 'vaccination_staff_annual')
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

daily as (
    select
        entity,
        case entity when 'covid_powiat_daily' then 'covid_persons' else 'flu_persons' end as measure_code,
        'D' as frequency,
        cast(trim(col_1) as date) as period_start,
        case entity when 'covid_powiat_daily' then 'powiat' else 'wojewodztwo' end as area_level,
        case entity when 'covid_powiat_daily' then trim(col_4) else upper(trim(col_2)) end as area_code,
        case entity when 'covid_powiat_daily' then trim(col_3) else trim(col_2) end as area_name,
        case entity when 'covid_powiat_daily' then trim(col_2) end as voivodeship_name,
        cast(null as varchar) as staff_type,
        cast(null as varchar) as provider_type,
        trim(case entity when 'covid_powiat_daily' then col_5 else col_3 end) as value_text,
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from newest
    where entity in ('covid_powiat_daily', 'flu_voivodeship_daily')
),

staff_wide as (
    select *
    from newest
    where entity = 'vaccination_staff_annual'
),

staff as (
    unpivot staff_wide
    on col_4 as covid_vaccinations, col_5 as flu_vaccinations, col_6 as covid_staff, col_7 as flu_staff
    into name measure_code value value_text
),

annual as (
    select
        entity,
        measure_code,
        'A' as frequency,
        make_date(cast(trim(col_1) as integer), 1, 1) as period_start,
        'country' as area_level,
        'PL' as area_code,
        'Polska' as area_name,
        cast(null as varchar) as voivodeship_name,
        trim(col_2) as staff_type,
        trim(col_3) as provider_type,
        trim(value_text) as value_text,
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from staff
),

unioned as (
    select * from daily
    union all
    select * from annual
)

select
    entity,
    measure_code,
    frequency,
    period_start,
    case frequency when 'A' then strftime(period_start, '%Y') else strftime(period_start, '%Y-%m-%d') end
        as period_label,
    area_level,
    area_code,
    area_name,
    voivodeship_name,
    staff_type,
    provider_type,
    case when regexp_full_match(value_text, '[0-9]+') then cast(value_text as bigint) end as value,
    value_text,
    case
        when value_text = '<5' then 'suppressed_lt5'
        when not regexp_full_match(value_text, '[0-9]+') then 'unparsed'
        when frequency = 'A' and year(period_start) >= cast(left(source_version, 4) as integer) then 'partial_year'
        else 'ok'
    end as value_status,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from unioned
