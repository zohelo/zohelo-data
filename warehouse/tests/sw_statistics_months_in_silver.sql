-- sw_statistics: every report month in Bronze (bronze.sw_statistics_cells, entity = YYYY-MM) yields Silver rows. A
-- workbook the Silver model no longer reads (a renamed sheet title, an entity in another shape) would otherwise drop
-- its month silently; returns the month missing.
with bronze_months as (
    select distinct entity
    from {{ source('sw_statistics', 'sw_statistics_cells') }}
),

silver_months as (
    select distinct entity
    from {{ ref('sw_statistics_monthly') }}
)

select b.entity
from bronze_months as b
left join silver_months as s on b.entity = s.entity
where s.entity is null
