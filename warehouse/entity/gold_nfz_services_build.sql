-- Gold build stage of the NFZ statistics API, services (JGP), by rule (docs/gold-coverage.md; rule in
-- docs/sources/nfz_services.md "Gold by rule"): every published value of the basic-data table ("Dane ogólne") of every
-- benefit, for Poland and the 16 NFZ regional branches, in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the files of
-- silver.nfz_services_basic_data as one block. Relations:
--   silver      the data files of silver.nfz_services_basic_data (catalog × benefit × period × area)
--   geo_map     gold.map_geography rows of nfz_services ('PL'; branch code n -> voivodeship TERC 2n)
--   measure_key = nfz_services:nfz_services_basic_data:<unit>:<catalog>:<benefit code>:<measure>@<A|S>: each benefit
--                 is its own measure, as in the curated stage (the API publishes no total over benefits, and the
--                 benefits of one catalog overlap); the catalog stays in the key because a code is only unique within
--                 it; a half-year table is its own measure (@S), never folded into the year (D35, gold-coverage.md 6)
--   value       = as published (D33; counts, %, days, PLN, NFZ points; the API terms forbid modifying the data)
--   date_key    = 1 January of the table's year, frequency A; for an exact half-year table (period_kind 'part_year',
--                 1 January-30 June or 1 July-31 December) its first day, frequency S; breakdown {} (is_total)
--   geography   = 'PL' or the branch's voivodeship through the map; a code the map does not know stays _X
--   name        = the benefit's name in its newest whole year (else its newest half-year; one name per measure, the
--                 same on every run) and the field
-- Not loaded: a null (a value the API does not publish, e.g. average values after 2016; the ratio, length of stay
-- and average values of a row without hospitalisations, set null in Silver because the API writes a placeholder 0),
-- a part-year table that is not an exact half-year (e.g. 1 February-31 December: a benefit changed within a year;
-- its dates fit no frequency), a half-year that more than one table of the benefit covers for one area (nothing is
-- chosen between), and every record of a table x area the API answered more than once (area_records > 1: nothing is
-- chosen between; tests/nfz_services_repeated_areas.sql lists them). Published zeros (a branch without
-- hospitalisations: 0 patients, 0 hospitalisations) are loaded as published. A second record of one table, area and
-- field would repeat series_key × date_key and reject the block.
with periods as (
    select
        s.*,
        case
            when s.period_kind = 'year' then 'A'
            when
                (s.period_start = make_date(s.year, 1, 1) and s.period_end = make_date(s.year, 6, 30))
                or (s.period_start = make_date(s.year, 7, 1) and s.period_end = make_date(s.year, 12, 31))
                then 'S'
        end as frequency
    from silver as s
    where s.area_records = 1
),

names as (
    select
        catalog,
        benefit_code,
        coalesce(
            arg_max(benefit_name, year) filter (where frequency = 'A'),
            arg_max(benefit_name, period_start) filter (where frequency = 'S')
        ) as newest_benefit_name
    from periods
    where frequency is not null
    group by catalog, benefit_code
),

halves_covered_twice as (
    select
        catalog,
        benefit_code,
        period_start,
        area_code
    from periods
    where frequency = 'S'
    group by all
    having count(distinct table_id) > 1
),

years as (
    select
        p.*,
        n.newest_benefit_name,
        case
            when p.frequency = 'A' then cast(p.year as varchar)
            when month(p.period_start) = 1 then p.year || '-S1'
            else p.year || '-S2'
        end as period_label
    from periods as p
    inner join names as n on p.catalog = n.catalog and p.benefit_code = n.benefit_code
    left join halves_covered_twice as t
        on
            p.catalog = t.catalog
            and p.benefit_code = t.benefit_code
            and p.period_start = t.period_start
            and p.area_code = t.area_code
    where p.frequency = 'A' or (p.frequency = 'S' and t.catalog is null)
),

fields as (
    select *
    from (
        values
        ('number-of-hospitalizations', 'hospitalisations', 'hospitalisations', 'hospitalisations', 'hospitalisations'),
        ('number-of-patients', 'patients', 'persons', 'persons', 'patients'),
        (
            'ratio-of-rehospitalizations',
            'hospitalisations_per_patient',
            'hospitalisations_per_patient',
            'hospitalisations per patient',
            'hospitalisations per patient'
        ),
        ('percentage', 'percentage', 'pct', '%', 'share (percentage)'),
        ('percentage-of-sections', 'percentage_of_section', 'pct', '%', 'share in the section (percentage-of-sections)'),
        ('duration-of-hospitalization-mediana', 'stay_median', 'days', 'days', 'median length of stay'),
        ('duration-of-hospitalization-mode', 'stay_mode', 'days', 'days', 'modal length of stay'),
        ('average-value-of-hospitalization', 'value_per_stay', 'PLN', 'PLN', 'average value of a hospitalisation'),
        (
            'average-value-of-hospitalization-points',
            'value_per_stay_points',
            'points',
            'NFZ points',
            'average value of a hospitalisation in points'
        ),
        ('average-value-of-drg', 'value_per_group', 'PLN', 'PLN', 'average value of the JGP group'),
        ('average-value-of-drg-points', 'value_per_group_points', 'points', 'NFZ points', 'average value of the JGP group in points')
    ) as t (api_field, measure_slug, unit_code, unit_name, measure_label)
),

long as (
    select
        y.catalog,
        y.benefit_code,
        y.newest_benefit_name,
        y.area_code,
        y.year,
        y.frequency,
        y.period_start,
        y.period_label,
        y.source_version,
        y.raw_sha256,
        v.api_field,
        v.value
    from years as y
    cross join lateral (
        values
        ('number-of-hospitalizations', y.number_of_hospitalizations),
        ('number-of-patients', y.number_of_patients),
        ('ratio-of-rehospitalizations', y.ratio_of_rehospitalizations),
        ('percentage', y.percentage),
        ('percentage-of-sections', y.percentage_of_sections),
        ('duration-of-hospitalization-mediana', y.duration_median_days),
        ('duration-of-hospitalization-mode', y.duration_mode_days),
        ('average-value-of-hospitalization', y.average_value_of_hospitalization_pln),
        ('average-value-of-hospitalization-points', y.average_value_of_hospitalization_points),
        ('average-value-of-drg', y.average_value_of_drg_pln),
        ('average-value-of-drg-points', y.average_value_of_drg_points)
    ) as v (api_field, value)
)

select
    'nfz_services' as source_system,
    'nfz_services_basic_data' as block_id,
    'NFZ JGP statistics: basic data of every benefit, Poland and NFZ branches (annual and half-yearly)' as block_name,
    'nfz_services:nfz_services_basic_data:'
    || f.unit_code
    || ':'
    || o.catalog
    || ':'
    || o.benefit_code
    || ':'
    || f.measure_slug
    || '@'
    || o.frequency as measure_key,
    o.newest_benefit_name || ' (' || o.catalog || ' ' || o.benefit_code || ') — ' || f.measure_label as measure_name,
    o.catalog || '|' || o.benefit_code || '|' || o.api_field as measure_codes,
    f.unit_code,
    f.unit_name,
    o.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    o.frequency,
    o.period_start as date_key,
    o.period_label,
    '{}' as breakdown_json,
    cast(null as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    true as is_total,
    cast(o.value as double) as value,
    'ok' as observation_status_key,
    o.source_version,
    o.raw_sha256
from long as o
inner join fields as f on o.api_field = f.api_field
left join geo_map as g on o.area_code = g.source_code
where o.value is not null and not isnan(o.value) and not isinf(o.value)
