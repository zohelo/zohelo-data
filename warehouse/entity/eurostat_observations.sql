-- Silver: Eurostat observations, typed. Applied by the loader to ONE Bronze file (one dataset
-- version) at a time; `bronze` is that file. The result replaces the dataset's partition in
-- silver.eurostat_observations, so Silver always holds exactly the newest version of every
-- dataset (design #875). Columns kept as published stay in Bronze (value_text, period_key).
--   time_period: SDMX format (2023Q1 -> 2023-Q1, 2023M01 -> 2023-01, 2023S1 -> 2023-S1, 2023W01 -> 2023-W01)
--   value: null for ':' or empty; status_code: Eurostat flags as published
--   value_code: the common code of warehouse/clean_rules/value_codes.csv for status_code (null = normal value);
--     value is null for the codes missing, secret and not_applicable when the publisher wrote nothing or 0
--   time units (TIME_SP, PTP_TIME, published as hh:mm): value in minutes, unit_code MN, and the unit of
--     before becomes the last breakdown ("unit"); a text with a time unit that is no time has no value
--   breakdown_dimensions / breakdown_codes: the series dimensions other than freq, unit and geo
--     (and "unit" last for a time unit)
-- The loader makes the table: a column here stands in SILVER_COLUMNS of ingestion/to_bronze/eurostat/entities.py, same order.
with src as (
    select
        *,
        unit_code as source_unit,
        unit_code in ('TIME_SP', 'PTP_TIME') as is_time,
        regexp_matches(value_text, '^\d+:[0-5]\d$') as is_clock
    from bronze
),

codes as (
    select source_system, publisher_code, nullif(code, '') as value_code
    from read_csv('warehouse/clean_rules/value_codes.csv', all_varchar = true)
),

coded as (
    select
        src.*,
        c.value_code,
        case
            when is_time and is_clock
                then try_cast(split_part(value_text, ':', 1) as double) * 60
                    + try_cast(split_part(value_text, ':', 2) as double)
            when is_time then null
            else try_cast(nullif(nullif(value_text, ':'), '') as double)
        end as number_value
    from src
    left join codes as c
        on c.source_system = 'eurostat' and c.publisher_code = src.status_code
)
select
    dataset_id,
    freq_code,
    case when is_time then 'MN' else source_unit end as unit_code,
    geo_code,
    case
        when regexp_matches(period_key, '^\d{4}-?Q[1-4]$')
            then regexp_replace(period_key, '^(\d{4})-?Q([1-4])$', '\1-Q\2')
        when regexp_matches(period_key, '^\d{4}-?S[12]$')
            then regexp_replace(period_key, '^(\d{4})-?S([12])$', '\1-S\2')
        when regexp_matches(period_key, '^\d{4}-?W\d{2}$')
            then regexp_replace(period_key, '^(\d{4})-?W(\d{2})$', '\1-W\2')
        when regexp_matches(period_key, '^\d{4}M\d{2}$')
            then regexp_replace(period_key, '^(\d{4})M(\d{2})$', '\1-\2')
        else period_key
    end as time_period,
    case
        when value_code in ('missing', 'secret', 'not_applicable') and coalesce(number_value, 0) = 0
            then null
        else number_value
    end as value,
    status_code,
    array_to_string(list_concat(
        list_filter(
            list_zip(string_split(series_dimensions, ','), string_split(series_key, ',')),
            lambda x: x[1] not in ('freq', 'unit', 'geo')
        ).apply(lambda x: x[1]),
        if(is_time, ['unit'], []::varchar[])
    ), ',') as breakdown_dimensions,
    array_to_string(list_concat(
        list_filter(
            list_zip(string_split(series_dimensions, ','), string_split(series_key, ',')),
            lambda x: x[1] not in ('freq', 'unit', 'geo')
        ).apply(lambda x: x[2]),
        if(is_time, [source_unit], []::varchar[])
    ), ',') as breakdown_codes,
    raw_sha256,
    source_version,
    value_code
from coded
