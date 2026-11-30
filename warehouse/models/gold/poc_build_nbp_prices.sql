{{ config(alias='build_nbp_prices', tags=['gold_block']) }}
{# Gold build stage: NBP core inflation indices (PLG-035) and inflation expectations of enterprises (PLG-036),
   observations of silver.nbp_prices_core_inflation and silver.nbp_prices_inflation_expectations. Every Silver value:
   - block core_inflation: one measure per index x base x frequency (the CPI and the four core measures, same
     period of the previous year = 100 for M, Q and A, previous period = 100 for M and Q): the measure code ends with
     the frequency, so each measure_key has one frequency (series_key carries none);
   - block inflation_expectations: one measure per answer (per cent of firms) and the balance statistic, quarterly
     (the survey month's quarter).
   Codes come from Silver's closed lists (index_code, base_code, answer_code: not_null and accepted_values there),
   never from a column position. Poland only (geography 'PL', no breakdown). Values and units as published (D33, no
   rescaling); only cells with a number (cell_status 'ok'). #}
with core as (
    select
        'core_inflation' as block_id,
        'NBP core inflation indices' as block_name,
        index_code || '_' || base_code || '_' || lower(frequency) as measure_code,
        case index_code
            when 'cpi' then 'CPI'
            when 'excl_administered' then 'Core inflation net of administered prices'
            when 'excl_volatile' then 'Core inflation net of most volatile prices'
            when 'excl_food_energy' then 'Core inflation net of food and energy prices'
            when 'trimmed_mean_15' then 'Core inflation, 15% trimmed mean'
        end
        || ', ' || case
            when frequency = 'A' then 'annual average, previous year = 100'
            when base_code = 'py' and frequency = 'M' then 'same month of the previous year = 100'
            when base_code = 'py' and frequency = 'Q' then 'same quarter of the previous year = 100'
            when frequency = 'M' then 'previous month = 100'
            else 'previous quarter = 100'
        end || ' (NBP)' as measure_name,
        unit_code,
        case unit_code
            when 'index_py_100' then 'index, same period of the previous year = 100'
            else 'index, previous period = 100'
        end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_prices_core_inflation') }}
    where cell_status = 'ok' and value is not null
),

expectations as (
    select
        'inflation_expectations' as block_id,
        'NBP inflation expectations of enterprises' as block_name,
        answer_code as measure_code,
        case answer_code
            when 'balance' then 'Inflation expectations of enterprises, balance statistic'
            when 'rise_faster' then 'Enterprises expecting prices to rise faster than current inflation'
            when 'rise_similar' then 'Enterprises expecting prices to rise at the pace of current inflation'
            when 'rise_slower' then 'Enterprises expecting prices to rise more slowly than current inflation'
            when 'unchanged' then 'Enterprises expecting prices to stay the same'
            when 'fall' then 'Enterprises expecting prices to fall'
            when 'dont_know' then 'Enterprises with no view on prices (don''t know)'
        end
        || case when answer_code = 'balance' then '' else ', % of firms' end
        || ', next 12 months (NBP Quick Monitoring)' as measure_name,
        unit_code,
        case unit_code when 'balance' then 'balance statistic' else '% of firms' end as unit_name,
        frequency,
        period_date,
        period_label,
        value,
        source_version,
        raw_sha256
    from {{ ref('nbp_prices_inflation_expectations') }}
    where cell_status = 'ok' and value is not null
),

rows_in as (
    select * from core
    union all
    select * from expectations
)

select
    'nbp_prices' as source_system,
    block_id,
    block_name,
    'nbp_prices:' || block_id || ':' || unit_code || ':' || measure_code as measure_key,
    measure_name,
    measure_code as measure_codes,
    unit_code,
    unit_name,
    'PL' as geography_source_code,
    'PL' as geography_key,
    frequency,
    period_date as date_key,
    period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    value,
    'ok' as observation_status_key,
    source_version,
    raw_sha256
from rows_in
