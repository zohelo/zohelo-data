-- nbp_banking banking sector data (PLG-037): in the two current workbooks every month between a sheet's first and
-- last has values, and the four quarterly frozen sheets (Loans-19 to Loans-22) have every quarter. The other frozen
-- sheets are not checked for gaps: they leave whole periods empty as published (IS-4 dividend income: January and
-- February of each year, and 2013-03 for statistical confidentiality) and never change. Every marked period
-- has its note, and the current workbooks' sheets end in the same month. A period row, heading or unit that stops
-- matching in a new release fails here (or in the unique and not_null tests) instead of thinning a series silently.
-- One test per Silver model (it reads only nbp_banking_sector).
with sheets as (
    select
        entity,
        sheet_name,
        any_value(frequency) as frequency,
        count(distinct period_date) as found,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_banking_sector') }}
    group by all
),

gaps as (  -- months without a value inside a monthly sheet
    select
        s.entity,
        s.sheet_name,
        count(*) as missing
    from sheets as s
    cross join lateral (
        select unnest(generate_series(s.first_period, s.last_period, interval 1 month))::date as month_start
    ) as m
    anti join {{ ref('nbp_banking_sector') }} as v
        on v.entity = s.entity and v.sheet_name = s.sheet_name and v.period_date = m.month_start
    where s.frequency = 'M' and s.entity in ('banking_sector', 'otc_derivatives')
    group by all
)

select
    entity || ' ' || sheet_name || ': ' || missing || ' months missing' as what
from gaps
union all
select entity || ' ' || sheet_name || ': quarters missing'
from sheets
where frequency = 'Q' and found <> date_diff('quarter', first_period, last_period) + 1
union all
select 'marked period without note: ' || entity || ' ' || sheet_name || ' ' || period_text
from {{ ref('nbp_banking_sector') }}
where period_marker is not null and period_note is null
group by entity, sheet_name, period_text
union all
select 'current sheet ends early: ' || entity || ' ' || sheet_name
from sheets
where
    entity in ('banking_sector', 'otc_derivatives')
    and last_period <> (select max(last_period) from sheets where entity in ('banking_sector', 'otc_derivatives'))
