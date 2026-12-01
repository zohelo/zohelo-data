-- nbp_banking senior loan officer survey: every statistic x question x item has a value for every quarter between its
-- first and last, all series of one horizon cover the same quarters, and the net and diffusion files hold the same
-- series. A survey column or an item row that stops matching in a new release fails here instead of thinning a series
-- silently. One test per Silver model (it reads only nbp_banking_credit_survey).
with series as (
    select
        statistic_code,
        question_no,
        item_code,
        horizon,
        count(distinct period_date) as found,
        min(period_date) as first_quarter,
        max(period_date) as last_quarter
    from {{ ref('nbp_banking_credit_survey') }}
    group by all
),

span as (
    select
        horizon,
        min(first_quarter) as first_quarter,
        max(last_quarter) as last_quarter
    from series
    group by all
),

per_statistic as (
    select
        question_no,
        item_code,
        count(distinct statistic_code) as statistics
    from series
    group by all
)

select
    s.statistic_code || ' q' || s.question_no || ' ' || s.item_code as what,
    s.found
from series as s
inner join span as p on s.horizon = p.horizon
where
    s.found <> date_diff('quarter', s.first_quarter, s.last_quarter) + 1
    or s.first_quarter <> p.first_quarter
    or s.last_quarter <> p.last_quarter
union all
select
    'q' || question_no || ' ' || item_code || ' not in both files' as what,
    statistics as found
from per_statistic
where statistics <> 2
