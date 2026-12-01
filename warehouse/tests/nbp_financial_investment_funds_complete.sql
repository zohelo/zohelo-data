-- nbp_financial investment funds: every item of a sheet has a cell (a value or a marker) in every quarter column of
-- the sheet, and the quarters of a sheet are consecutive. In the file of 16 Nov 2026 every item row is filled from
-- Q2 2010 to Q3 2026 (66 quarters). A row whose label or indentation changes gets a new item_code, so its old series
-- ends early and fails here; a column whose quarter does not match its place has no period (not_null fails).
-- One test per Silver model (it reads only nbp_financial_investment_funds).
with sheets as (
    select
        sheet_name,
        count(distinct period_date) as quarters,
        min(period_date) as first_period,
        max(period_date) as last_period
    from {{ ref('nbp_financial_investment_funds') }}
    group by all
),

items as (
    select
        sheet_name,
        item_code,
        count(distinct period_date) as found
    from {{ ref('nbp_financial_investment_funds') }}
    group by all
)

select
    'item incomplete' as problem,
    i.sheet_name,
    i.item_code,
    i.found,
    s.quarters
from items as i
inner join sheets as s on i.sheet_name = s.sheet_name
where i.found <> s.quarters
union all
select
    'quarters not consecutive' as problem,
    sheet_name,
    null as item_code,
    quarters as found,
    date_diff('quarter', first_period, last_period) + 1 as quarters
from sheets
where quarters <> date_diff('quarter', first_period, last_period) + 1
