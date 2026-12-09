{{ config(severity='warn') }}
-- Gold redesign P3 PR 3 (#3659, #3649): a series of gold.dim_series has one frequency, the smallest of the frequency
-- facts it stands in (poc_dim_series.sql), and measure_dimensions takes a measure's time members from
-- gold.dim_measure.frequencies. Lists the measures whose series stand in more than one frequency fact (the same
-- series_key in two of fact_annual, fact_semiannual, fact_quarterly, fact_monthly and fact_daily), with how many
-- series and which frequencies: dim_series shows only one frequency of those series. Warns on any.
with facts as (
    select distinct
        series_key,
        measure_key,
        frequency
    from {{ ref('poc_fact_annual') }}
    union
    select distinct
        series_key,
        measure_key,
        frequency
    from {{ ref('poc_fact_semiannual') }}
    union
    select distinct
        series_key,
        measure_key,
        frequency
    from {{ ref('poc_fact_quarterly') }}
    union
    select distinct
        series_key,
        measure_key,
        frequency
    from {{ ref('poc_fact_monthly') }}
    union
    select distinct
        series_key,
        measure_key,
        frequency
    from {{ ref('poc_fact_daily') }}
),

series as (
    select
        series_key,
        measure_key,
        list(distinct frequency order by frequency) as frequencies
    from facts
    group by series_key, measure_key
    having count(distinct frequency) > 1
)

select
    measure_key,
    count(*) as series,
    list(distinct array_to_string(frequencies, '|') order by array_to_string(frequencies, '|')) as frequencies
from series
group by measure_key
