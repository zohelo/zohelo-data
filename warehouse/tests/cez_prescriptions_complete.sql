-- cez_prescriptions: both entities are there, every month of the voivodeship file names all 16 voivodeships (the
-- fulfilled prescriptions of each voivodeship are published every month), an ATC code is a letter and two letters or
-- digits (the file has BE0 and QJ0 besides shapes like C09) or _EMPTY (the file's empty ATC field), and each entity's
-- newest file is one file. One test per Silver model (it reads only this model); no rows at all is the source before
-- its first load. Returns one row per failed rule.
with p as (
    select * from {{ ref('cez_prescriptions') }}
),

checks as (
    select 'entity missing: ' || e.entity as problem
    from (values ('rx_voivodeship_monthly'), ('rx_atc_monthly')) as e (entity)
    where exists (select 1 from p) and not exists (select 1 from p where p.entity = e.entity)
    union all
    select 'month without all 16 voivodeships: ' || period_label
    from p
    where entity = 'rx_voivodeship_monthly' and area_code <> '_BRAK_DANYCH'
    group by period_label
    having count(distinct area_code) <> 16
    union all
    select 'ATC code not 3 characters: ' || atc_code
    from p
    where entity = 'rx_atc_monthly' and not regexp_full_match(atc_code, '[A-Z][A-Z0-9][A-Z0-9]|_EMPTY')
    union all
    select 'several files for ' || entity
    from p
    group by entity
    having count(distinct raw_sha256) > 1
)

select problem from checks
