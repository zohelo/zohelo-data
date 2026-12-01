-- nbp_reserves: every workbook (entity) and currency sheet in Bronze yields Silver rows. A sheet whose header rows
-- the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without Silver
-- rows. The two note sheets of pap.xlsx (footnotes, methodological notes) stay in Bronze by design.
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_reserves', 'nbp_reserves_cells') }}
    where not (entity = 'reserves_liquidity' and sheet_name not in ('PLN', 'EUR', 'USD'))
),

silver_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ ref('nbp_reserves_reserve_assets') }}
    union all
    select distinct
        'reserves_liquidity' as entity,
        sheet_name
    from {{ ref('nbp_reserves_liquidity') }}
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
