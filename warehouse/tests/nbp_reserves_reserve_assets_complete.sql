-- nbp_reserves official reserve assets: every series (entity x sheet x component) has a value for every month or
-- year between its first and last period, and the three currency sheets of a workbook cover the same components and
-- periods. A column or row that stops matching in a new release fails here instead of thinning a series silently.
-- One test per Silver model (it reads only nbp_reserves_reserve_assets).
with series as (
    select
        entity,
        sheet_name,
        component_code,
        frequency,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_reserves_reserve_assets') }}
    group by all
),

gaps as (
    select
        'gap' as problem,
        entity,
        sheet_name,
        component_code,
        found,
        first_period,
        last_period
    from series
    where
        found <> case frequency
            when 'M' then date_diff('month', first_period, last_period) + 1
            when 'A' then date_diff('year', first_period, last_period) + 1
        end
),

sheets_differ as (
    select
        'sheets differ' as problem,
        entity,
        string_agg(sheet_name, ',') as sheet_name,
        component_code,
        count(distinct found) as found,
        min(first_period) as first_period,
        max(last_period) as last_period
    from series
    group by entity, component_code
    having count(*) <> 3 or count(distinct found) > 1 or count(distinct first_period) > 1
)

select * from gaps
union all
select * from sheets_differ
