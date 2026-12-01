-- nbp_prices inflation expectations: every answer (and the balance) has a value for every quarter between its first
-- and last survey, and every answer covers the same quarters. A survey row or a column that stops matching in a new
-- release fails here instead of thinning a series silently. One test per Silver model (it reads only
-- nbp_prices_inflation_expectations).
with answers as (
    select
        answer_code,
        count(distinct period_date) as found,
        min(period_date) as first_quarter,
        max(period_date) as last_quarter
    from {{ ref('nbp_prices_inflation_expectations') }}
    group by all
),

span as (
    select
        min(first_quarter) as first_quarter,
        max(last_quarter) as last_quarter
    from answers
)

select a.*
from answers as a
cross join span as s
where
    a.found <> date_diff('quarter', a.first_quarter, a.last_quarter) + 1
    or a.first_quarter <> s.first_quarter
    or a.last_quarter <> s.last_quarter
