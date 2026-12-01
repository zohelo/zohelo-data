-- cez_vaccination_coverage: one snapshot day; every gmina code has 7 digits and starts with its powiat code, which
-- starts with its voivodeship code; every gmina has the 17 published values; one file (one raw_sha256). One test per
-- Silver model (it reads only this model); no rows at all is the source before its first load. Returns one row per
-- failed rule.
with v as (
    select * from {{ ref('cez_vaccination_coverage') }}
),

checks as (
    select 'several snapshot days' as problem
    from v
    having count(distinct snapshot_date) > 1
    union all
    select 'gmina code not 7 digits under its powiat and voivodeship: ' || gmina_code
    from v
    where
        not regexp_full_match(gmina_code, '[0-3][0-9]{6}')
        or left(gmina_code, 4) <> powiat_code
        or left(powiat_code, 2) <> voivodeship_code
    union all
    select 'gmina without 17 values: ' || gmina_code
    from v
    group by gmina_code
    having count(*) <> 17
    union all
    select 'several files'
    from v
    having count(distinct raw_sha256) > 1
)

select problem from checks
