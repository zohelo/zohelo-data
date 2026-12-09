{{ config(alias='build_cez_care_reports', tags=['gold_block']) }}
{# Gold build stage: Centrum e-Zdrowia MZ-06 and MZ-11 statements (silver.cez_care_values; register PLS-040). Block
   mz06: the two school-nurse tables (primary and special schools; all schools), by voivodeship and Poland, per school
   year (A, date_key = 1 January of the year the school year starts, period_label '2023/2024'). Block mz11: the
   outpatient-forms table by voivodeship and Poland, and eight powiat tables by powiat and Poland (active care of
   children and of adults, infant check-ups, preventive advice under 3, preventive examinations of children and youth,
   nurses' and midwives' infant visits, persons declared to a primary-care doctor), per report year (A, 1 January).
   One measure per table column: measure_code = <table_code>_c<column number, two digits>, guarded by the Silver test
   cez_care_values_complete (one heading per table and position in every year); measure_name = the table's name and
   the column heading of the newest report year as published ('_' shown as spaces). measure_key
   cez_care_reports:<block>:number:<measure_code>; unit 'number' as published ("Liczba ..."). Values as published
   (D33); empty fields are not loaded and nothing is summed. Not in this stage: the two ICD-10 condition tables
   (conditions_children, conditions_adults; about 114,000 values a year), which stay in Silver for the per-block
   Gold load (D35). #}
with v as (
    select *
    from {{ ref('cez_care_values') }}
    where value_status = 'ok' and table_code not in ('conditions_children', 'conditions_adults')
),

names as (
    select
        table_code,
        column_number,
        arg_max(column_heading, report_year) as heading
    from v
    group by table_code, column_number
),

tables as (
    select * from (
        values
        ('school_nurses_primary', 'School nurses and hygienists, primary and special schools (MZ-06)'),
        ('school_nurses_all', 'School nurses and hygienists, all schools (MZ-06)'),
        ('outpatient_forms', 'Day, home and other non-hospital care forms (MZ-11)'),
        ('active_care_children', 'Children and youth aged 0-18 under active care (MZ-11)'),
        ('active_care_adults', 'Persons aged 19 and over under active care (MZ-11)'),
        ('infant_checkups', 'Patronage advice and medical check-ups of infants (MZ-11)'),
        ('infant_advice', 'Preventive advice for children under 3 (MZ-11)'),
        ('preventive_exams', 'Preventive medical examinations of children and youth (MZ-11)'),
        ('nurse_infant_visits', 'Nurses'' patronage visits and screening of infants (MZ-11)'),
        ('midwife_infant_visits', 'Midwives'' and nurses'' preventive visits to infants (MZ-11)'),
        ('phc_declarations', 'Persons declared to a primary health care doctor (MZ-11)')
    ) as t (table_code, table_name)
),

geo_map as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'cez_care_reports'
)

select
    'cez_care_reports' as source_system,
    case when v.report_form = 'MZ-06' then 'mz06' else 'mz11' end as block_id,
    case
        when v.report_form = 'MZ-06' then 'Centrum e-Zdrowia: health care of school pupils (MZ-06)'
        else 'Centrum e-Zdrowia: outpatient care statements (MZ-11)'
    end as block_name,
    'cez_care_reports:' || case when v.report_form = 'MZ-06' then 'mz06' else 'mz11' end || ':number:'
    || v.table_code || '_c' || lpad(cast(v.column_number as varchar), 2, '0') as measure_key,
    t.table_name || ': ' || trim(regexp_replace(replace(n.heading, '_', ' '), '\s+', ' ', 'g')) as measure_name,
    v.table_code || '_c' || lpad(cast(v.column_number as varchar), 2, '0') as measure_codes,
    'number' as unit_code,
    'number' as unit_name,
    v.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(v.report_year, 1, 1) as date_key,
    v.period_label,
    '{}' as breakdown_json,
    '{}' as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    v.value,
    'ok' as observation_status_key,
    v.source_version,
    v.raw_sha256
from v
inner join tables as t on v.table_code = t.table_code
inner join names as n on v.table_code = n.table_code and v.column_number = n.column_number
left join geo_map as g on v.area_code = g.source_code
