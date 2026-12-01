-- cez_ari: every entity in Bronze (bronze.cez_ari_rows) yields Silver rows. A file the Silver model no longer reads
-- (an entity renamed or left out of its filter) would otherwise drop the series silently; returns the entity missing.
with bronze_entities as (
    select distinct entity
    from {{ source('cez_ari', 'cez_ari_rows') }}
),

silver_entities as (
    select distinct entity from {{ ref('cez_ari_weekly') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
