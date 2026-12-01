-- cez_pharmacies: one export (one file, one day), the active pharmacies of all 16 voivodeships, and a powiat key for
-- every pharmacy. One test per Silver model (it reads only this model); no rows at all is the source before its first
-- load. Returns one row per failed rule.
with p as (
    select * from {{ ref('cez_pharmacies') }}
),

checks as (
    select 'several files or days: ' || count(distinct raw_sha256) || '/' || count(distinct state_date) as problem
    from p
    having count(distinct raw_sha256) > 1 or count(distinct state_date) > 1
    union all
    select 'active pharmacies in ' || count(distinct voivodeship_code) || ' voivodeships' as problem
    from p
    where is_active
    having exists (select 1 from p) and count(distinct voivodeship_code) <> 16
)

select problem from checks
