-- nbp_banking: every workbook (entity) in Bronze yields Silver rows from its data sheets. A sheet whose period column
-- or headings the Silver models no longer find would otherwise drop out silently; returns the entity and data sheet
-- without Silver rows. The survey's 'Questions and definitions ' and 'Metadata' sheets are text and feed no model.
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_banking', 'nbp_banking_cells') }}
    where sheet_name in ('Capital_Ratio', 'Own_Funds', 'Time series')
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
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
