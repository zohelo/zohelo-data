-- Written by python -m warehouse.kpi_rules.calculated from calculated.yaml. Do not change it by hand.
{{ config(materialized='table') }}

(
with wages as (
    select 'wages' as input, fact.geography_key, fact.date_key, arg_min(fact.value, list_position(['gus_dbw:376_2_184_1:184'], fact.measure_key)) as value
    from {{ ref('fact_labour_market_monthly') }} as fact
    inner join {{ ref('poc_dim_series') }} as series on fact.series_key = series.series_key and series.is_total
    where
        fact.measure_key in ('gus_dbw:376_2_184_1:184')
        and fact.frequency = 'M'
        and fact.geography_key <> '_X'
        and fact.value is not null
    group by fact.geography_key, fact.date_key
), prices as (
    select 'prices' as input, fact.geography_key, fact.date_key, arg_min(fact.value, list_position(['gus_dbw:305_739_5_1:5', 'gus_dbw:305_1722_5_1:5'], fact.measure_key)) as value
    from {{ ref('fact_prices_monthly') }} as fact
    inner join {{ ref('poc_dim_series') }} as series on fact.series_key = series.series_key and series.is_total
    where
        fact.measure_key in ('gus_dbw:305_739_5_1:5', 'gus_dbw:305_1722_5_1:5')
        and fact.frequency = 'M'
        and fact.geography_key <> '_X'
        and fact.value is not null
    group by fact.geography_key, fact.date_key
)

select
    'real_wage_growth' as kpi_key,
    geography_key,
    date_key,
    'M' as frequency,
    case when isfinite(result) then result end as value,
    'pct' as unit_key,
    'calculated' as source_system,
    case
        when missing <> '' then 'no value: ' || missing || ' missing'
        when result is null or not isfinite(result) then 'no value: division by zero'
        else ''
    end as reason
from (
    select
        geography_key,
        date_key,
        ((wages / prices) - 1) * 100 as result,
        concat_ws(', ', case when wages is null then 'wages' end, case when prices is null then 'prices' end) as missing
    from (
        select
            geography_key,
            date_key,
            max(value) filter (where input = 'wages') as wages,
            max(value) filter (where input = 'prices') as prices
        from (select * from wages union all select * from prices)
        group by geography_key, date_key
    )
)
)
union all
(
with rate as (
    select 'rate' as input, fact.geography_key, fact.date_key, arg_min(fact.value, list_position(['nbp_interest_rates:ref'], fact.measure_key)) as value
    from {{ ref('fact_external_financial_monthly') }} as fact
    inner join {{ ref('poc_dim_series') }} as series on fact.series_key = series.series_key and series.is_total
    where
        fact.measure_key in ('nbp_interest_rates:ref')
        and fact.frequency = 'M'
        and fact.geography_key <> '_X'
        and fact.value is not null
    group by fact.geography_key, fact.date_key
), prices as (
    select 'prices' as input, fact.geography_key, fact.date_key, arg_min(fact.value, list_position(['gus_dbw:305_739_5_1:5', 'gus_dbw:305_1722_5_1:5'], fact.measure_key)) as value
    from {{ ref('fact_prices_monthly') }} as fact
    inner join {{ ref('poc_dim_series') }} as series on fact.series_key = series.series_key and series.is_total
    where
        fact.measure_key in ('gus_dbw:305_739_5_1:5', 'gus_dbw:305_1722_5_1:5')
        and fact.frequency = 'M'
        and fact.geography_key <> '_X'
        and fact.value is not null
    group by fact.geography_key, fact.date_key
)

select
    'real_interest_rate' as kpi_key,
    geography_key,
    date_key,
    'M' as frequency,
    case when isfinite(result) then result end as value,
    'pct' as unit_key,
    'calculated' as source_system,
    case
        when missing <> '' then 'no value: ' || missing || ' missing'
        when result is null or not isfinite(result) then 'no value: division by zero'
        else ''
    end as reason
from (
    select
        geography_key,
        date_key,
        rate - (prices - 100) as result,
        concat_ws(', ', case when rate is null then 'rate' end, case when prices is null then 'prices' end) as missing
    from (
        select
            geography_key,
            date_key,
            max(value) filter (where input = 'rate') as rate,
            max(value) filter (where input = 'prices') as prices
        from (select * from rate union all select * from prices)
        group by geography_key, date_key
    )
)
)
