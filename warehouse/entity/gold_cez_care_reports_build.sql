-- Gold build stage of the Centrum e-Zdrowia MZ-06 and MZ-11 statements (register PLS-040), by rule
-- (docs/gold-coverage.md; rule in docs/sources/cez_care_reports.md "Gold by rule"): every published value of
-- silver.cez_care_values, all thirteen tables and every report year, in the common observation shape (the 21 columns
-- of poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block.
-- Relations:
--   silver      the data files of silver.cez_care_values (one value: table x report year x area x column position)
--   geo_map     gold.map_geography rows of cez_care_reports (the static rows of macros/sources/cez_care_reports.sql:
--               4-digit TERYT powiat codes, voivodeship names in capitals, PL; never Silver)
--   block_id    = cez_care_values (the Silver table)
--   measure_key = cez_care_reports:cez_care_values:number:<measure codes>@A; one frequency (A) for every key
--     the two ICD-10 condition tables (conditions_children, conditions_adults): a table is a row of condition groups,
--       each a run of columns in a fixed order: children 7 (total, ages 0-2, 3-4, 5-9, 10-14, 15-18, persons found for
--       the first time in the year), adults 6 (total, ages 19-34, 35-54, 55-64, 65 and more, first time); group g
--       (two digits, from 01) holds positions 2 + (g - 1) x run to 1 + g x run. Measure codes
--       <table>.g<gg>.persons (persons with the condition on 31 December; breakdown age, _T = the total column) and
--       <table>.g<gg>.first_time (no breakdown). The group is keyed by its place, not by its printed ICD-10 code:
--       the children's table prints G80 for two groups (columns 23-29 and 65-71) with different values
--     the other eleven tables: <table>.c<column number, two digits>, one measure per column (the rule of the curated
--       poc_build_cez_care_reports), no breakdown
--   measure_name = table and group (ICD-10 code as printed in the group's total column of the newest report year,
--                columns named) or table and column heading of the newest report year; the adults' first-time column
--                of group 01 (position 7) is printed "C00-C97, D00-D48 osoby u których ... po raz pierwszy" in every
--                year, but it is the A15-A19, B90 group's (its total, position 2, is the sum of positions 3-6, and the
--                C00-C97 group's own first-time column is position 13): no name is taken from a non-total heading
--   position guard: the Silver test cez_care_values_complete keeps one heading per table and position in every
--                year, so a column that moves fails Silver before it reaches this stage; Dev trial checked every
--                position's heading against its place in the run (see docs/sources/cez_care_reports.md)
--   unit        = number as published ("Liczba ..."), never rescaled (D33)
--   geography   = PL, the powiat by its 4-digit TERYT code, the voivodeship by its name, through the source's static
--                rows of the map; a code without a Gold area stays _X with its code
--   date_key    = 1 January of the report year (MZ-11, period_label 'Y') or of the year the school year starts
--                (MZ-06, period_label 'Y/Y+1'), frequency A
--   status      = ok; a published 0 is 0
-- Not loaded: nothing is dropped from Silver (value_status is 'ok' on every row, its accepted_values test); an empty
-- field is no cell in Bronze and no row in Silver, never 0. No sum is computed. The curated poc_build_cez_care_reports
-- (blocks mz06 and mz11, its own keys) stays the KPI layer.
with v as (
    select
        s.*,
        case s.table_code when 'conditions_children' then 7 when 'conditions_adults' then 6 end as run_length
    from silver as s
    where s.value_status = 'ok' and s.value is not null
),

slotted as (
    select
        v.*,
        (v.column_number - 2) // v.run_length + 1 as group_number,
        (v.column_number - 2) % v.run_length as slot
    from v
),

headings as (
    select
        table_code,
        column_number,
        arg_max(column_heading, report_year) as heading
    from v
    group by table_code, column_number
),

groups as (
    select
        s.table_code,
        s.group_number,
        trim(regexp_replace(
            regexp_replace(replace(h.heading, '_', ' '), '\s*og[oó][lł]em[0-9]*\s*$', '', 'i'), '\s+', ' ', 'g'
        )) as group_label
    from (select distinct table_code, group_number, column_number from slotted where slot = 0) as s
    inner join headings as h on s.table_code = h.table_code and s.column_number = h.column_number
),

tables as (
    select * from (
        values
        ('school_nurses_primary', 'School nurses and hygienists, primary and special schools (MZ-06)'),
        ('school_nurses_all', 'School nurses and hygienists, all schools (MZ-06)'),
        ('outpatient_forms', 'Day, home and other non-hospital care forms (MZ-11)'),
        ('active_care_children', 'Children and youth aged 0-18 under active care (MZ-11)'),
        ('active_care_adults', 'Persons aged 19 and over under active care (MZ-11)'),
        ('conditions_children', 'Conditions found in children and youth under active care (MZ-11)'),
        ('conditions_adults', 'Conditions found in persons aged 19 and over under active care (MZ-11)'),
        ('infant_checkups', 'Patronage advice and medical check-ups of infants (MZ-11)'),
        ('infant_advice', 'Preventive advice for children under 3 (MZ-11)'),
        ('preventive_exams', 'Preventive medical examinations of children and youth (MZ-11)'),
        ('nurse_infant_visits', 'Nurses'' patronage visits and screening of infants (MZ-11)'),
        ('midwife_infant_visits', 'Midwives'' and nurses'' preventive visits to infants (MZ-11)'),
        ('phc_declarations', 'Persons declared to a primary health care doctor (MZ-11)')
    ) as t (table_code, table_name)
),

ages as (
    select * from (
        values
        ('conditions_children', 1, '0-2'), ('conditions_children', 2, '3-4'), ('conditions_children', 3, '5-9'),
        ('conditions_children', 4, '10-14'), ('conditions_children', 5, '15-18'),
        ('conditions_adults', 1, '19-34'), ('conditions_adults', 2, '35-54'), ('conditions_adults', 3, '55-64'),
        ('conditions_adults', 4, '65+')
    ) as a (table_code, slot, age_code)
),

cells as (
    select
        s.*,
        s.slot = s.run_length - 1 as is_first_time,
        case
            when s.run_length is null
                then s.table_code || '.c' || lpad(cast(s.column_number as varchar), 2, '0')
            else s.table_code || '.g' || lpad(cast(s.group_number as varchar), 2, '0')
                || case when s.slot = s.run_length - 1 then '.first_time' else '.persons' end
        end as measure_code,
        case
            when s.run_length is null or s.slot = s.run_length - 1 then null
            when s.slot = 0 then '_T'
            else a.age_code
        end as age_code
    from slotted as s
    left join ages as a on s.table_code = a.table_code and s.slot = a.slot
)

select
    'cez_care_reports' as source_system,
    'cez_care_values' as block_id,
    'Centrum e-Zdrowia MZ-06 and MZ-11 statements: every published value' as block_name,
    'cez_care_reports:cez_care_values:number:' || c.measure_code || '@A' as measure_key,
    case
        when c.run_length is null
            then t.table_name || ': ' || trim(regexp_replace(replace(h.heading, '_', ' '), '\s+', ' ', 'g'))
        else t.table_name || ': ICD-10 ' || g.group_label || ' (columns '
            || cast(2 + (c.group_number - 1) * c.run_length as varchar) || '-'
            || cast(1 + c.group_number * c.run_length as varchar) || '), '
            || case
                when c.is_first_time then 'persons in whom the condition was found for the first time in the year'
                else 'persons with the condition, by age'
            end
    end as measure_name,
    c.measure_code as measure_codes,
    'number' as unit_code,
    'number' as unit_name,
    c.area_code as geography_source_code,
    coalesce(gm.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(c.report_year, 1, 1) as date_key,
    c.period_label,
    case when c.age_code is null then '{}' else cast(json_object('age', c.age_code) as varchar) end
        as breakdown_json,
    case
        when c.age_code is null then cast(null as varchar)
        else cast(json_object('age', case when c.age_code = '_T' then 'ogółem' else c.age_code end) as varchar)
    end as breakdown_label_json,
    cast(null as varchar) as sex_code,
    coalesce(c.age_code, '_T') = '_T' as is_total,
    c.value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from cells as c
inner join tables as t on c.table_code = t.table_code
inner join headings as h on c.table_code = h.table_code and c.column_number = h.column_number
left join groups as g on c.table_code = g.table_code and c.group_number = g.group_number
left join geo_map as gm on c.area_code = gm.source_code
