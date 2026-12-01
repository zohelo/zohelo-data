-- Gold build stage of the KG PSP standard summary tables (register EX-003), by rule (docs/gold-coverage.md; rule in
-- docs/sources/kgpsp_interventions.md "Gold by rule"): every published value of silver.kgpsp_interventions_counts,
-- tables 1 (incidents by type and size) and 10 (deaths and injured by group), every year and every area as published,
-- in the common observation shape (the 21 columns of poc_build_nbp.sql, same order). Applied by
-- warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.kgpsp_interventions_counts (year x table x area x area name x measure)
--   geo_map     gold.map_geography rows of kgpsp_interventions (static TERYT rows of
--               macros/sources/kgpsp_interventions.sql, never Silver)
--   block_id    = kgpsp_interventions_counts (the Silver table)
--   measure_key = kgpsp_interventions:kgpsp_interventions_counts:<unit>:<measure_code>@A; unit incidents (table 1:
--                 the source's codes P ... OGÓŁEM) or persons (table 10: <event>:<group>:<outcome>), names as in the
--                 curated stage. The codes of the two tables never coincide; one frequency (A) per measure
--   geography   = the area as published: PL and the voivodeship code WW of the 2016-2022 voivodeship workbooks, the
--                 gmina code WWPPGG of the 2023-on workbooks (gmina types 1, 2, 3, Warsaw districts 8 and the
--                 delegations 9 of the macro). No sums: from 2023 Poland and the voivodeships are not published, so
--                 they are not here (the curated stage sums them under its own rule). Two cases stay _X with their
--                 code, so they are in Gold and never placed on a wrong area:
--                   'gmina:<code>:<name>'  a code printed for two gminas in one year and table (2024: 060303,
--                                          100102, 200209; nothing is chosen between them)
--                   'city_row:<code>'      the row WWPP01 of a city with districts (Wrocław 026401, Łódź 106101,
--                                          Kraków 126101, Warszawa 146501, Poznań 306101): printed next to the
--                                          district rows, it is not the whole city that TERYT's WWPP01 means (2024
--                                          Warszawa: 19 rows; 2025 prints the one row alone, 1,852 incidents against
--                                          22,847 summed over 19 rows in 2024)
--   breakdown   = '{}' and is_total for every row (each measure code is its own measure, as in the curated stage)
--   value       = as published (D33: counts, never rescaled); a published 0 is a 0
--   date_key    = 1 January of the report year (frequency A), period_label YYYY
--   status      = ok (the tables carry no flags)
-- Not loaded: a cell that is not a number (value_status not_numeric, no value; never 0). The curated
-- poc_build_kgpsp_interventions stays the KPI layer; each of its published rows (2016-2022) is a row here.
with cells as (
    select
        s.*,
        count(distinct s.area_name) over (partition by s.report_year, s.table_code, s.area_code) as names_of_code
    from silver as s
    where s.value_status = 'ok' and s.value is not null
),

coded as (
    select
        c.*,
        case
            when c.area_level = 'country' then 'PL'
            when c.area_level = 'voivodeship' then c.area_code
            when c.names_of_code > 1 then 'gmina:' || c.area_code || ':' || c.area_name
            when c.area_code in ('026401', '106101', '126101', '146501', '306101') then 'city_row:' || c.area_code
            else c.area_code
        end as geography_source_code,
        case c.table_code when '1' then 'incidents' else 'persons' end as unit_code
    from cells as c
),

incident_names as (
    select *
    from (
        values
        ('P', 'Fires'), ('P/M', 'Small fires'), ('P/Ś', 'Medium fires'), ('P/D', 'Large fires'),
        ('P/BD', 'Very large fires'), ('MZ', 'Local hazards'), ('MZ/M', 'Small local hazards'),
        ('MZ/L', 'Local hazards of local extent'), ('MZ/Ś', 'Medium local hazards'), ('MZ/D', 'Large local hazards'),
        ('MZ/K', 'Giant local hazards or natural disasters'), ('AF', 'False alarms'),
        ('A/Z', 'False alarms, malicious'), ('A/DW', 'False alarms in good faith'),
        ('A/IW', 'False alarms from detection systems'), ('OGÓŁEM', 'Incidents, all types')
    ) as t (code, name)
)

select
    'kgpsp_interventions' as source_system,
    'kgpsp_interventions_counts' as block_id,
    'KG PSP standard summary tables 1 and 10: every published value' as block_name,
    'kgpsp_interventions:kgpsp_interventions_counts:' || c.unit_code || ':' || c.measure_code || '@A' as measure_key,
    case
        when c.table_code = '1' then n.name
        else
            case split_part(c.measure_code, ':', 3) when 'smiertelne' then 'Deaths' when 'ranni' then 'Injured' end
            || case split_part(c.measure_code, ':', 1)
                when 'P' then ' in fires' when 'MZ' then ' in local hazards'
                when 'OGÓŁEM' then ' in fires and local hazards'
            end
            || case split_part(c.measure_code, ':', 2)
                when 'ratownicy' then ', rescuers' when 'strazacy' then ', of which firefighters'
                when 'inne_osoby' then ', other persons' when 'dzieci' then ', of which children'
                when 'ogolem' then ', all persons'
            end
    end || ' (State Fire Service, standard tables)' as measure_name,
    c.table_code || ':' || c.measure_code as measure_codes,
    c.unit_code,
    c.unit_code as unit_name,
    c.geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(c.report_year, 1, 1) as date_key,
    cast(c.report_year as varchar) as period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(c.value as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from coded as c
left join incident_names as n on c.table_code = '1' and c.measure_code = n.code
left join geo_map as g on c.geography_source_code = g.source_code
