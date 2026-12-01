-- nbp_payments cards: every quarter (Q) or year (A) between a sheet's first and last period has values, and the total
-- of each sheet (cards in issue, transactions, ATMs, merchants) has a value in the sheet's last period. A header
-- column or an item text that stops matching in a new release fails here instead of thinning a series silently.
-- Single items may start late or stop (' - ' cells), so they are not checked one by one. One test per Silver model
-- (it reads only nbp_payments_cards).
with sheets as (
    select
        entity,
        sheet_name,
        frequency,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_payments_cards') }}
    group by all
),

totals as (
    select * from (
        values
        ('cards', 'total_number'),
        ('card_transactions_number', 'total'),
        ('card_transactions_value', 'total'),
        ('atms', 'number_of_atms'),
        ('acquiring', 'merchants')
    ) as t (entity, item_code)
),

last_totals as (
    select
        s.entity,
        s.sheet_name,
        t.item_code,
        count(c.value) as found
    from sheets as s
    inner join totals as t on s.entity = t.entity
    left join {{ ref('nbp_payments_cards') }} as c
        on
            s.entity = c.entity
            and s.sheet_name = c.sheet_name
            and t.item_code = c.item_code
            and s.last_period = c.period_date
    group by all
)

select
    entity || ' ' || sheet_name as what,
    found
from sheets
where found <> date_diff(case frequency when 'Q' then 'quarter' else 'year' end, first_period, last_period) + 1
union all
select
    entity || ' ' || sheet_name || ' ' || item_code || ' in the last period' as what,
    found
from last_totals
where found <> 1
union all
select
    t.entity || ' without rows' as what,
    0 as found
from totals as t
where t.entity not in (select entity from sheets)
