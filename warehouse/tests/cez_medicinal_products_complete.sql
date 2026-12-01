-- cez_medicinal_products: one export (one file, one day), both product types present, and nearly every product
-- (at least 90 %; 95.0 % on 29 Nov 2026) with an ATC code. One test per Silver model (it reads only this model); no
-- rows at all is the source before its first load. Returns one row per failed rule.
with p as (
    select * from {{ ref('cez_medicinal_products') }}
),

checks as (
    select 'several files or days: ' || count(distinct raw_sha256) || '/' || count(distinct state_date) as problem
    from p
    having count(distinct raw_sha256) > 1 or count(distinct state_date) > 1
    union all
    select 'product types: ' || count(distinct product_type) as problem
    from p
    having exists (select 1 from p) and count(distinct product_type) <> 2
    union all
    select 'products with an ATC code: ' || count(*) filter (where len(atc_codes) > 0) || ' of ' || count(*) as problem
    from p
    having count(*) filter (where len(atc_codes) > 0) < 0.9 * count(*)
)

select problem from checks
