-- Gold measures of ONE block (docs/gold-coverage.md): one row per measure of the block's build stage
-- (`build`): the catalogue entry with its unit, frequency, size and period range. The indicator dimension's columns
-- (Gold redesign P4, #3665 choice 5, one key formula with gold.dim_indicator): indicator_sk, source_sk and unit_sk are
-- poc_sk of measure_key, source_system and the unit code (macros/poc_keys.sql), computed here, never joined; additivity,
-- additivity_basis, domain_key and subject_area come from `assignment` (gold_measure_assignment.sql, prepared before
-- this model). subject_area routes the measure's rows: to gold.fact_<subject_area>_<frequency>, or ('_U') to
-- gold.<source>_observations (gold_observations.sql).
with measures as (
    select
        measure_key,
        any_value(source_system) || ':' || any_value(block_id) as dataset_key,
        any_value(source_system) as source_system,
        any_value(block_id) as block_id,
        any_value(block_name) as block_name,
        any_value(measure_name) as measure_name,
        any_value(measure_codes) as measure_codes,
        any_value(unit_code) as unit_key,
        any_value(unit_name) as unit_name,
        any_value(frequency) as frequency,
        min(date_key) as first_date,
        max(date_key) as last_date,
        count(
            distinct geography_key
            || case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end
            || '|'
            || breakdown_json
        ) as series,
        count(*) as points,
        count(distinct geography_key) as areas,
        count(*) filter (where geography_key = '_X') as points_geography_unmatched,
        count(*) filter (where is_total) as points_total_series,
        -- the newest version of the measure's files (a measure can span files: GUS DBW has one per year)
        max(source_version) as source_version,
        arg_max(raw_sha256, (coalesce(source_version, ''), raw_sha256)) as raw_sha256
    from build
    group by measure_key
)

select
    m.*,
    cast(cast(cast('0x' || substr(md5('indicator|' || m.measure_key), 1, 16) as ubigint) as bit) as bigint)
        as indicator_sk,
    cast(cast(cast('0x' || substr(md5('source|' || m.source_system), 1, 16) as ubigint) as bit) as bigint) as source_sk,
    cast(cast(cast('0x' || substr(md5('unit|' || coalesce(m.unit_key, '_U')), 1, 16) as ubigint) as bit) as bigint)
        as unit_sk,
    a.additivity,
    a.additivity_basis,
    a.domain_key,
    a.subject_area
from measures as m
left join assignment as a on m.measure_key = a.measure_key
