{# Centrum e-Zdrowia / Ministry of Health, COVID-19 daily reports (register PLS-038, dane.gov.pl dataset 2477;
   bronze.cez_open_data_wide_rows, newest file of each entity): one row per report day and area, the figures as
   published, typed. Three entities:
   covid_powiat_archive and covid_voivodeship_archive (one CSV per report day, 24 Nov 2020 to 16 Sep 2021; the
   report day is the date in the member name, the day the figures were published; stan_rekordu_na, where the
   layout has it, is record_date): area_code = the TERYT code after the leading "t" (4-digit powiat, 2-digit
   voivodeship), PL for "Cały kraj" (t0000, t00); covid_national_history (Poland, report days 3 Mar to 23 Nov 2020,
   dates dd.mm.yyyy, thousands separated by spaces). Grain: entity x area_code x report_date.
   A field the member's layout does not have is NULL; an empty published field is NULL too (never 0). A non-empty
   field that is not a number is NULL and counted in unparsed_cells (the completeness test requires 0). Counts are
   whole numbers, published as 540 or 540.0 (the files of November 2020) or 13 774 (the national history); the rate
   per 10,000 residents with a point or a comma. #}
{% set counts = [
    ('cases', 'col_3', 'col_3'),
    ('deaths', 'col_5', 'col_5'),
    ('deaths_covid_only', 'col_6', 'null'),
    ('deaths_with_comorbidities', 'col_7', 'null'),
    ('poz_test_orders', 'col_8', 'null'),
    ('recoveries', 'col_9', 'col_7'),
    ('quarantine', 'col_10', 'col_10'),
    ('tests_total', 'col_11', 'null'),
    ('tests_positive', 'col_12', 'null'),
    ('tests_negative', 'col_13', 'null'),
    ('tests_other', 'col_14', 'null'),
    ('cases_cumulative', 'null', 'col_4'),
    ('deaths_cumulative', 'null', 'col_6'),
    ('recoveries_cumulative', 'null', 'col_8'),
    ('active_cases', 'null', 'col_9'),
    ('under_surveillance', 'null', 'col_11'),
] %}
with newest as (
    select *
    from {{ source('cez_open_data', 'cez_open_data_wide_rows') }}
    where entity in ('covid_powiat_archive', 'covid_voivodeship_archive', 'covid_national_history')
    qualify rank() over (partition by entity order by source_version desc, ingested_at desc) = 1
),

fields as (
    select
        entity,
        member,
        case
            when entity = 'covid_national_history' then cast(try_strptime(trim(col_2), '%d.%m.%Y') as date)
            else cast(try_strptime(left(member, 8), '%Y%m%d') as date)
        end as report_date,
        case when entity <> 'covid_national_history' then try_cast(trim(col_16) as date) end as record_date,
        case
            when entity = 'covid_national_history' then 'country'
            when trim(col_15) in ('t0000', 't00') then 'country'
            when regexp_full_match(trim(col_15), 't[0-9]{4}') then 'powiat'
            when regexp_full_match(trim(col_15), 't[0-9]{2}') then 'wojewodztwo'
            else 'unknown'
        end as area_level,
        case
            when entity = 'covid_national_history' then 'PL'
            when trim(col_15) in ('t0000', 't00') then 'PL'
            else substr(trim(col_15), 2)
        end as area_code,
        case
            when entity = 'covid_national_history' then 'Polska'
            when entity = 'covid_powiat_archive' then trim(col_2)
            else trim(col_1)
        end as area_name,
        case when entity <> 'covid_national_history' then trim(col_1) end as voivodeship_name,
        case when entity <> 'covid_national_history' then trim(col_4) end as rate_text,
        {% for name, archive, history in counts %}
            replace(replace(trim(
                case when entity = 'covid_national_history' then {{ history }} else {{ archive }} end
            ), ' ', ''), chr(160), '') as {{ name }}_text,
        {% endfor %}
        source_row_number,
        raw_sha256,
        source_version,
        ingested_at
    from newest
),

checked as (
    select
        *,
        {% for name, archive, history in counts %}
            regexp_full_match({{ name }}_text, '[0-9]+(\.0+)?') as {{ name }}_ok,
        {% endfor %}
        regexp_full_match(rate_text, '[0-9]+([.,][0-9]+)?') as rate_ok
    from fields
)

select
    entity,
    member,
    report_date,
    strftime(report_date, '%Y-%m-%d') as period_label,
    record_date,
    area_level,
    area_code,
    area_name,
    voivodeship_name,
    {% for name, archive, history in counts %}
        case when {{ name }}_ok then cast(cast({{ name }}_text as double) as bigint) end as {{ name }},
    {% endfor %}
    case when rate_ok then cast(replace(rate_text, ',', '.') as double) end as cases_per_10k,
    (case when rate_text <> '' and not rate_ok then 1 else 0 end)
    {% for name, archive, history in counts %}
        + (case when {{ name }}_text <> '' and not {{ name }}_ok then 1 else 0 end)
    {% endfor %}
        as unparsed_cells,
    source_row_number,
    raw_sha256,
    source_version,
    ingested_at
from checked
