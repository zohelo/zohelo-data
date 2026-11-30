-- nbp_prices core inflation: every series (sheet x index x base) has a value for every period between its first
-- and last period (months, quarters or years by sheet). A period row or a column that stops matching in a new release
-- fails here instead of thinning a series silently. One test per Silver model (it reads only
-- nbp_prices_core_inflation).
with series as (
    select
        sheet_name,
        index_code,
        base_code,
        frequency,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_prices_core_inflation') }}
    group by all
)

select
    *,
    case frequency
        when 'M' then date_diff('month', first_period, last_period) + 1
        when 'Q' then date_diff('quarter', first_period, last_period) + 1
        when 'A' then date_diff('year', first_period, last_period) + 1
    end as wanted
from series
where
    found <> case frequency
        when 'M' then date_diff('month', first_period, last_period) + 1
        when 'Q' then date_diff('quarter', first_period, last_period) + 1
        when 'A' then date_diff('year', first_period, last_period) + 1
    end
