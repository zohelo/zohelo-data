-- Gold build stage of the NFZ statistics API, services (JGP), by rule (docs/gold-coverage.md; rule in
-- docs/sources/nfz_services.md "Gold by rule"): every published value of the basic-data table ("Dane ogólne") of every
-- benefit, for Poland and the 16 NFZ regional branches, in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the files of
-- silver.nfz_services_basic_data as one block. Relations:
--   silver      the data files of silver.nfz_services_basic_data (catalog × benefit × period × area)
--   geo_map     gold.map_geography rows of nfz_services ('PL'; branch code n -> voivodeship TERC 2n)
--   measure_key = nfz_services:nfz_services_basic_data:<unit>:<catalog>:<benefit code>:<measure>@A: each benefit is its
--                 own measure, as in the curated stage (the API publishes no total over benefits, and the benefits of
--                 one catalog overlap); the catalog stays in the key because a code is only unique within it
--   value       = as published (D33; counts, %, days, PLN, NFZ points; the API terms forbid modifying the data)
--   date_key    = 1 January of the table's year, frequency A; breakdown {} (is_total)
--   geography   = 'PL' or the branch's voivodeship through the map; a code the map does not know stays _X
--   name        = the benefit's name in its newest year (one name per measure, the same on every run) and the field
-- Not loaded: a null (a value the API does not publish, e.g. average values after 2016; the ratio, length of stay
-- and average values of a row without hospitalisations, set null in Silver because the API writes a placeholder 0),
-- a part-year table (period_kind 'part_year': a benefit changed within a year; its own dates fit no frequency), and
-- every record of a table x area the API answered more than once (area_records > 1: nothing is chosen between;
-- tests/nfz_services_repeated_areas.sql lists them). Published zeros (a branch without hospitalisations: 0
-- patients, 0 hospitalisations) are loaded as published. A second record of one table, area and field would repeat
-- series_key × date_key and reject the block.
with years as (
    select
        s.*,
        arg_max(s.benefit_name, s.year) over (partition by s.catalog, s.benefit_code) as newest_benefit_name
    from silver as s
    where s.period_kind = 'year' and s.area_records = 1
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
        y.period_start,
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
    'NFZ JGP statistics: basic data of every benefit, Poland and NFZ branches (annual)' as block_name,
    'nfz_services:nfz_services_basic_data:'
    || f.unit_code
    || ':'
    || o.catalog
    || ':'
    || o.benefit_code
    || ':'
    || f.measure_slug
    || '@A' as measure_key,
    o.newest_benefit_name || ' (' || o.catalog || ' ' || o.benefit_code || ') — ' || f.measure_label as measure_name,
    o.catalog || '|' || o.benefit_code || '|' || o.api_field as measure_codes,
    f.unit_code,
    f.unit_name,
    o.area_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    o.period_start as date_key,
    cast(o.year as varchar) as period_label,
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
