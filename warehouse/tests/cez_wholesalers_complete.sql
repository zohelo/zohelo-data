-- cez_wholesalers: one export (one file, one day) and at least one active wholesaler. One test per Silver model (it
-- reads only this model); no rows at all is the source before its first load. Returns one row per failed rule.
with w as (
    select * from {{ ref('cez_wholesalers') }}
),

checks as (
    select 'several files or days: ' || count(distinct raw_sha256) || '/' || count(distinct state_date) as problem
    from w
    having count(distinct raw_sha256) > 1 or count(distinct state_date) > 1
    union all
    select 'no active wholesaler' as problem
    from w
    having exists (select 1 from w) and count(*) filter (where is_active) = 0
)

select problem from checks
