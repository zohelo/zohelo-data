-- uokik_decisions: every decision entry (@unid) of the newest Bronze export yields one Silver row, and every Bronze
-- entity (export) yields Silver rows; returns the entity with the decision entries counted on each side. A Silver
-- filter or join that drops entries would otherwise thin the index silently.
with newest as (
    select
        entity,
        unid
    from {{ source('uokik_decisions', 'uokik_decisions_entries') }}
    qualify rank() over (partition by entity order by ingested_at desc) = 1
),

bronze as (
    select
        entity,
        count(unid) as decisions
    from newest
    group by entity
),

silver as (
    select
        entity,
        count(*) as decisions
    from {{ ref('uokik_decisions') }}
    group by entity
)

select
    b.entity,
    b.decisions as bronze_decisions,
    coalesce(s.decisions, 0) as silver_decisions
from bronze as b
left join silver as s on b.entity = s.entity
where coalesce(s.decisions, 0) <> b.decisions or b.decisions = 0
