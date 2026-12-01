-- nbp_payments: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose header row, period
-- labels or item texts the Silver models no longer find would otherwise drop out silently; returns the entity and
-- sheet without Silver rows. Every sheet of the eight workbooks is a data sheet.
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_payments', 'nbp_payments_cells') }}
),

silver_sheets as (
    select distinct
        entity,
        case entity
            when 'cash_structure' then '1-structure'
            when 'cash_flows' then '2-lodgements, withdrawals'
            when 'cash_return_rate' then '3-FRoR'
        end as sheet_name
    from {{ ref('nbp_payments_cash') }}
    union all
    select distinct
        entity,
        sheet_name
    from {{ ref('nbp_payments_cards') }}
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
