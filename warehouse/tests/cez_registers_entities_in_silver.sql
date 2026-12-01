-- cez_registers: every entity in Bronze yields Silver rows. A file the Silver models no longer read would otherwise
-- drop its register silently; returns the entity missing.
with bronze_entities as (
    select distinct entity from {{ source('cez_registers', 'cez_registers_pharmacies') }}
    union
    select distinct entity from {{ source('cez_registers', 'cez_registers_products') }}
    union
    select distinct entity from {{ source('cez_registers', 'cez_registers_wholesalers') }}
),

silver_entities as (
    select distinct entity from {{ ref('cez_pharmacies') }}
    union
    select distinct entity from {{ ref('cez_medicinal_products') }}
    union
    select distinct entity from {{ ref('cez_wholesalers') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
