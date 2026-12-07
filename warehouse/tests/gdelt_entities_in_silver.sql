-- gdelt: every entity in Bronze (bronze.gdelt_timeline) yields Silver rows in gdelt_daily. A file the Silver model no
-- longer reads would otherwise drop the series silently; returns the entity missing.
with bronze_entities as (
    select distinct entity
    from {{ source('gdelt', 'gdelt_timeline') }}
),

silver_entities as (
    select distinct entity from {{ ref('gdelt_daily') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
