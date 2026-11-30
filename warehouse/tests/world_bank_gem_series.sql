-- World Bank GEM: every series of the curated Gold stage (macro poc_world_bank_gem_series) must be in Silver at the
-- frequency the stage builds, so a renamed or dropped series fails here instead of leaving a block empty. Silver holds
-- every series of source 15 (#2904); the ones the curated stage does not build are in Gold by rule
-- (warehouse/entity/gold_world_bank_gem_build.sql, which rejects a series it has no unit for). Returns the curated
-- series without Silver rows.
with landed as (
    select distinct
        series_code,
        frequency
    from {{ ref('gem_observations') }}
),

built as (
    select
        series_code,
        frequency
    from ({{ poc_world_bank_gem_series() }})
)

select
    b.series_code,
    b.frequency,
    'in the curated Gold stage, not in Silver' as problem
from built as b
left join landed as l on b.series_code = l.series_code and b.frequency = l.frequency
where l.series_code is null
