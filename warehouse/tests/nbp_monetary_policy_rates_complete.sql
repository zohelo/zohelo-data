-- nbp_monetary_policy (PLG-042): every one of the nine items has a value for every month from the first month of the
-- table to the newest month any item has (the files fill all items of a month together). A renamed item, a moved row
-- or a missing year file fails here instead of thinning a series silently. One test per Silver model.
with bounds as (
    select
        min(period_date) as first_month,
        max(period_date) as last_month
    from {{ ref('nbp_monetary_policy_rates') }}
),

found as (
    select
        item_code,
        count(distinct period_date) as months
    from {{ ref('nbp_monetary_policy_rates') }}
    group by all
)

select
    coalesce(f.item_code, 'items') as what,
    coalesce(f.months, 0) as months
from found as f
cross join bounds as b
where f.months <> date_diff('month', b.first_month, b.last_month) + 1
union all
select
    'items found' as what,
    count(*) as months
from found
having count(*) <> 9
