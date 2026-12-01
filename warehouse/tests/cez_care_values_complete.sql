-- cez_care_values: a table's column position has one heading (heading_key) in every report year, so the position is
-- a guarded key; each dataset has one report year and all thirteen tables; each entity is one file with a Poland
-- row; a powiat table names at least 370 powiats (380 in TERYT; the probe saw 379 or 380) and a voivodeship table
-- all 16 voivodeships. One test for this model (it reads only this model); no rows at all is the source before its
-- first load. Returns one row per failed rule.
with v as (
    select * from {{ ref('cez_care_values') }}
),

checks as (
    select 'headings differ: ' || table_code || ' column ' || column_number as problem
    from v
    group by table_code, column_number
    having count(distinct heading_key) > 1
    union all
    select 'dataset with several report years: ' || dataset_id
    from v
    group by dataset_id
    having count(distinct report_year) > 1
    union all
    select 'dataset without all 13 tables: ' || dataset_id
    from v
    group by dataset_id
    having count(distinct table_code) <> 13
    union all
    select 'report year in two datasets: ' || report_year
    from v
    group by report_year
    having count(distinct dataset_id) > 1
    union all
    select 'several files for ' || entity
    from v
    group by entity
    having count(distinct raw_sha256) > 1
    union all
    select 'no Poland row: ' || entity
    from v
    group by entity
    having count(*) filter (where area_code = 'PL') = 0
    union all
    select 'powiat table with few powiats: ' || entity
    from v
    group by entity
    having count(distinct area_code) filter (where area_level = 'powiat') between 1 and 369
    union all
    select 'voivodeship table without 16 voivodeships: ' || entity
    from v
    where table_code in ('school_nurses_primary', 'school_nurses_all', 'outpatient_forms')
    group by entity
    having count(distinct area_code) filter (where area_level = 'wojewodztwo') <> 16
)

select problem from checks
