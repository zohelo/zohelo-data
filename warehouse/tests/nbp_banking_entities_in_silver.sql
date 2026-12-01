-- nbp_banking: every workbook (entity) in Bronze yields Silver rows from its data sheets. A sheet whose period column
-- or headings the Silver models no longer find would otherwise drop out silently; returns the entity and data sheet
-- without Silver rows. The survey's 'Questions and definitions ' and 'Metadata' sheets are text and feed no model.
-- PLG-037 (banking sector data): every sheet with a 'Period' heading is a data sheet (62 of 69; the frozen workbooks'
-- 'Scheme-*' navigation diagrams and 'About' pages have none).
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_banking', 'nbp_banking_cells') }}
    where sheet_name in ('Capital_Ratio', 'Own_Funds', 'Time series')
    union all
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_banking', 'nbp_banking_cells') }}
    where
        entity in (
            'banking_sector', 'otc_derivatives', 'loans_1995', 'liabilities_1995', 'income_1995', 'derivatives_1995'
        )
        and cell_type <> 'merge' and lower(trim(value_text)) = 'period'
),

silver_sheets as (
    select distinct
        'capital_adequacy' as entity,
        sheet_name
    from {{ ref('nbp_banking_capital_adequacy') }}
    union all
    select distinct
        entity,
        'Time series' as sheet_name
    from {{ ref('nbp_banking_credit_survey') }}
    union all
    select distinct
        entity,
        sheet_name
    from {{ ref('nbp_banking_sector') }}
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
