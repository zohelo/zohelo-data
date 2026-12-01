-- cez_care_reports: every entity in Bronze (bronze.cez_care_reports_cells) yields Silver rows. A file whose heading
-- row the Silver model does not find (a new label in its first column, two heading rows) would otherwise drop its
-- table silently; returns the entity missing.
with bronze_entities as (
    select distinct entity
    from {{ source('cez_care_reports', 'cez_care_reports_cells') }}
),

silver_entities as (
    select distinct entity from {{ ref('cez_care_values') }}
)

select b.entity
from bronze_entities as b
left join silver_entities as s on b.entity = s.entity
where s.entity is null
