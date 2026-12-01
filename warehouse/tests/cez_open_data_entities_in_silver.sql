-- cez_open_data: every entity in Bronze (bronze.cez_open_data_rows, bronze.cez_open_data_wide_rows) yields Silver
-- rows. A file the Silver models no longer read (an entity renamed or left out of their filters) would otherwise drop
-- its series silently; returns the entity missing.
with bronze_entities as (
    select distinct entity
    from {{ source('cez_open_data', 'cez_open_data_rows') }}
    union
    select distinct entity
    from {{ source('cez_open_data', 'cez_open_data_wide_rows') }}
),

silver_entities as (
    select distinct entity from {{ ref('cez_vaccinations') }}
    union
    select distinct entity from {{ ref('cez_prescriptions') }}
    union
    select distinct entity from {{ ref('cez_covid_daily') }}
    union
    select distinct entity from {{ ref('cez_vaccination_coverage') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
