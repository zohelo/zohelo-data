-- Gold series of ONE block (docs/gold-coverage.md): one row per time series of the block's build stage
-- (`build`), with the columns of gold.dim_series plus the block's version. The breakdown is the key breakdown_sk of
-- the block's combination dimension (`combinations`: gold_breakdown_combinations.sql, written as
-- gold.<source>_breakdown; Gold redesign P3, #3649); series_key still holds the build stage's breakdown text, so no
-- series_key changes. sex_key is the combination's conformed sex key (gold_stage.map_sex; `_Z` without a sex slot,
-- `_X` for a code without an exact row). Rows are ordered by breakdown_sk, measure_key and geography_key, so the key
-- columns run-length encode (P3 PR 4 Dev trial: the smallest of the three layouts measured).
with series as (
    select
        measure_key
        || '|'
        || geography_key
        || case when geography_key = '_X' then ':' || coalesce(geography_source_code, '') else '' end
        || '|'
        || breakdown_json as series_key,
        any_value(breakdown_json) as series_breakdown,
        any_value(measure_key) as measure_key,
        any_value(geography_key) as geography_key,
        any_value(source_system) as source_system,
        any_value(block_id) as block_id,
        any_value(frequency) as frequency,
        any_value(unit_code) as unit_key,
        any_value(is_total) as is_total,
        min(date_key) as first_date,
        max(date_key) as last_date,
        count(*) as points,
        any_value(geography_source_code) as geography_source_code,
        any_value(source_version) as source_version,
        any_value(raw_sha256) as raw_sha256
    from build
    group by all
)

select
    s.series_key,
    s.measure_key,
    s.geography_key,
    s.source_system,
    s.block_id,
    s.frequency,
    s.unit_key,
    c.sex_key,
    s.is_total,
    s.first_date,
    s.last_date,
    s.points,
    s.geography_source_code,
    s.source_version,
    s.raw_sha256,
    c.breakdown_sk
from series as s
left join combinations as c on s.series_breakdown = c.breakdown_json
order by c.breakdown_sk, s.measure_key, s.geography_key
