-- cez_vaccinations: the three entities are all there, a COVID-19 area code is a 4-digit TERYT powiat code, an
-- influenza area is one of the 16 voivodeships, every staff-table year has the four measures on each row, and each
-- entity's newest file is one file (one raw_sha256). One test per Silver model (it reads only this model); no rows at
-- all is the source before its first load. Returns one row per failed rule.
with v as (
    select * from {{ ref('cez_vaccinations') }}
),

checks as (
    select 'entity missing: ' || e.entity as problem
    from (values ('covid_powiat_daily'), ('flu_voivodeship_daily'), ('vaccination_staff_annual')) as e (entity)
    where exists (select 1 from v) and not exists (select 1 from v where v.entity = e.entity)
    union all
    select 'covid area code not a powiat code: ' || area_code
    from v
    where measure_code = 'covid_persons' and not regexp_full_match(area_code, '[0-3][0-9][0-9][0-9]')
    union all
    select 'flu area not a voivodeship: ' || area_code
    from v
    where
        measure_code = 'flu_persons'
        and area_code not in (
            'DOLNOŚLĄSKIE', 'KUJAWSKO-POMORSKIE', 'LUBELSKIE', 'LUBUSKIE', 'ŁÓDZKIE', 'MAŁOPOLSKIE', 'MAZOWIECKIE',
            'OPOLSKIE', 'PODKARPACKIE', 'PODLASKIE', 'POMORSKIE', 'ŚLĄSKIE', 'ŚWIĘTOKRZYSKIE', 'WARMIŃSKO-MAZURSKIE',
            'WIELKOPOLSKIE', 'ZACHODNIOPOMORSKIE'
        )
    union all
    select 'staff row without four measures: ' || source_row_number
    from v
    where entity = 'vaccination_staff_annual'
    group by source_row_number
    having count(distinct measure_code) <> 4
    union all
    select 'several files for ' || entity
    from v
    group by entity
    having count(distinct raw_sha256) > 1
)

select problem from checks
