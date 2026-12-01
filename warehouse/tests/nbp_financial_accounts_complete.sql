-- nbp_financial financial accounts: every series (entity x consolidation x data type x item x instrument x sector x
-- debtor x creditor) has a value for every quarter or year between its first and last period, and reaches the newest
-- period of its file (in the files of 21 Oct 2026 every series does: stocks from the first period, transactions from
-- the next). A header or code that stops matching in a new release fails here instead of thinning or ending a series
-- silently. One test per Silver model (it reads only nbp_financial_accounts).
with series as (
    select
        entity,
        consolidation,
        data_type,
        item,
        instrument,
        sector,
        debtor,
        creditor,
        frequency,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_financial_accounts') }}
    group by all
),

newest as (
    select
        entity,
        max(last_period) as newest_period
    from series
    group by all
)

select
    s.*,
    n.newest_period
from series as s
inner join newest as n on s.entity = n.entity
where
    s.last_period <> n.newest_period
    or s.found <> case s.frequency
        when 'Q' then date_diff('quarter', s.first_period, s.last_period) + 1
        when 'A' then date_diff('year', s.first_period, s.last_period) + 1
    end
