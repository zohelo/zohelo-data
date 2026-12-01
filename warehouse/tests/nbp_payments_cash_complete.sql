-- nbp_payments cash: every month (cash_structure) or quarter (cash_flows, cash_return_rate) between a workbook's first
-- and last period has values; every item has a value in every period between its own first and last (500 zł
-- banknotes start in February 2017); and every item reaches its workbook's last period. A period row or a column that
-- stops matching in a new release (or a misread quarter label such as the 2.2 table's 'VI Q  20') fails here instead
-- of thinning a series silently. One test per Silver model (it reads only nbp_payments_cash).
with steps as (
    select
        entity,
        item_code,
        period_date,
        case when entity = 'cash_structure' then 'month' else 'quarter' end as step
    from {{ ref('nbp_payments_cash') }}
),

entities as (
    select
        entity,
        any_value(step) as step,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from steps
    group by all
),

items as (
    select
        entity,
        item_code,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from steps
    group by all
)

select
    entity as what,
    found
from entities
where found <> date_diff(step, first_period, last_period) + 1
union all
select
    i.entity || ' ' || i.item_code as what,
    i.found
from items as i
inner join entities as e on i.entity = e.entity
where i.found <> date_diff(e.step, i.first_period, i.last_period) + 1 or i.last_period <> e.last_period
