-- nbp_banking capital adequacy: every quarter between a sheet's first and last has values, and every item of the sheet
-- Capital_Ratio has a value for every quarter of the sheet. Own_Funds items may miss a quarter (cells left empty for
-- statistical confidentiality, the sheet's note), so only their sheet's quarters are checked. A period row or a column
-- that stops matching in a new release fails here instead of thinning a series silently. One test per Silver model
-- (it reads only nbp_banking_capital_adequacy).
with sheets as (
    select
        sheet_name,
        count(distinct period_date) as found,
        min(period_date) as first_quarter,
        max(period_date) as last_quarter
    from {{ ref('nbp_banking_capital_adequacy') }}
    group by all
),

ratio_items as (
    select
        item_code,
        count(distinct period_date) as found
    from {{ ref('nbp_banking_capital_adequacy') }}
    where sheet_name = 'Capital_Ratio'
    group by all
)

select
    sheet_name as what,
    found
from sheets
where found <> date_diff('quarter', first_quarter, last_quarter) + 1
union all
select
    'Capital_Ratio ' || i.item_code as what,
    i.found
from ratio_items as i
cross join (select found from sheets where sheet_name = 'Capital_Ratio') as s
where i.found <> s.found
