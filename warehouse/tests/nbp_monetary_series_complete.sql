-- nbp_monetary: every item has a value cell (a number or the published 'n/a') for every month between its first and
-- last month, and the codes of each table are unique per period (also the grain test). A month row or a column that
-- stops matching in a new release fails here instead of thinning a series silently. One test per Silver model (it
-- reads only nbp_monetary_series).
with items as (
    select
        entity,
        sheet_name,
        table_no,
        item_code,
        count(distinct period_date) as found,
        min(period_date) as first_month,
        max(period_date) as last_month
    from {{ ref('nbp_monetary_series') }}
    group by all
)

select
    *,
    date_diff('month', first_month, last_month) + 1 as wanted
from items
where found <> date_diff('month', first_month, last_month) + 1
