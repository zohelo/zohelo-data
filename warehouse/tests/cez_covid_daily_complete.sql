-- cez_covid_daily: the three entities are all there; every report day of the powiat archive has 380 powiats and
-- Poland, every day of the voivodeship archive 16 voivodeships and Poland; the archives have no missing report day
-- between their first and last, nor the national history; no field failed to parse; each entity's newest file is one
-- file (one raw_sha256). One test per Silver model (it reads only this model); no rows at all is the source before its
-- first load. Returns one row per failed rule.
with c as (
    select * from {{ ref('cez_covid_daily') }}
),

days as (
    select
        entity,
        report_date,
        count(*) filter (where area_level = 'powiat') as powiats,
        count(*) filter (where area_level = 'wojewodztwo') as voivodeships,
        count(*) filter (where area_level = 'country') as countries
    from c
    group by all
),

checks as (
    select 'entity missing: ' || e.entity as problem
    from (values ('covid_powiat_archive'), ('covid_voivodeship_archive'), ('covid_national_history')) as e (entity)
    where
        exists (select 1 from c)
        and not exists (
            select 1 from c
            where c.entity = e.entity
        )
    union all
    select 'powiat archive day without 380 powiats and Poland: ' || report_date
    from days
    where entity = 'covid_powiat_archive' and (powiats <> 380 or voivodeships <> 0 or countries <> 1)
    union all
    select 'voivodeship archive day without 16 voivodeships and Poland: ' || report_date
    from days
    where entity = 'covid_voivodeship_archive' and (voivodeships <> 16 or powiats <> 0 or countries <> 1)
    union all
    select 'national history day not one Poland row: ' || report_date
    from days
    where entity = 'covid_national_history' and (countries <> 1 or powiats + voivodeships <> 0)
    union all
    select 'report days missing in ' || entity
    from days
    group by entity
    having count(*) <> date_diff('day', min(report_date), max(report_date)) + 1
    union all
    select 'unparsed fields: ' || entity || ' ' || report_date || ' ' || area_code
    from c
    where unparsed_cells > 0
    union all
    select 'several files for ' || entity
    from c
    group by entity
    having count(distinct raw_sha256) > 1
)

select problem from checks
