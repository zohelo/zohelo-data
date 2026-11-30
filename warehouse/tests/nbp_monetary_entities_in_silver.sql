-- nbp_monetary: every data sheet of every workbook in Bronze (a sheet with a month in column 1) yields Silver rows. A
-- sheet whose month column or numbering row the Silver model no longer finds would otherwise drop out silently;
-- returns the entity and sheet without Silver rows.
with bronze_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ source('nbp_monetary', 'nbp_monetary_cells') }}
    where
        column_number = 1 and cell_type = 'n'
        and contains(lower(coalesce(number_format, '')), 'yy')
),

silver_sheets as (
    select distinct
        entity,
        sheet_name
    from {{ ref('nbp_monetary_series') }}
)

select
    b.entity,
    b.sheet_name
from bronze_sheets as b
left join silver_sheets as s on b.entity = s.entity and b.sheet_name = s.sheet_name
where s.sheet_name is null
