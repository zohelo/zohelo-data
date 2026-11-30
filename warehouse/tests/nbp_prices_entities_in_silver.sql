-- nbp_prices: every workbook (entity) and sheet in Bronze yields Silver rows. A sheet whose period column or
-- headings the Silver models no longer find would otherwise drop out silently; returns the entity and sheet without
-- Silver rows.
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_prices', 'nbp_prices_cells') }}
),

silver_sheets as (
    select distinct
        'core_inflation' as entity,
        sheet_name
    from {{ ref('nbp_prices_core_inflation') }}
    union all
    select distinct
        'inflation_expectations' as entity,
        'Data' as sheet_name
    from {{ ref('nbp_prices_inflation_expectations') }}
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
