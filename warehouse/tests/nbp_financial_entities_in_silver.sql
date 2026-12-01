-- nbp_financial: every workbook (entity) in Bronze yields Silver rows, and each of the six statistical sheets of the
-- investment funds workbook does. A file or sheet whose header the Silver models no longer find would otherwise drop
-- out silently; returns the entity and sheet without Silver rows. The Info sheets of the financial accounts files
-- (legend, unit) and the funds workbook's 'List of tables' stay in Bronze by design.
with bronze_parts as (
    select distinct
        entity,
        case when entity = 'investment_funds' then sheet_name else '' end as sheet_name
    from {{ source('nbp_financial', 'nbp_financial_cells') }}
    where not (entity = 'investment_funds' and sheet_name = 'List of tables')
),

silver_parts as (
    select distinct
        entity,
        '' as sheet_name
    from {{ ref('nbp_financial_accounts') }}
    union all
    select distinct
        'investment_funds' as entity,
        sheet_name
    from {{ ref('nbp_financial_investment_funds') }}
)

select
    b.entity,
    b.sheet_name
from bronze_parts as b
left join silver_parts as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.entity is null
