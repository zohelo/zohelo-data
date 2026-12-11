-- p7 trial: the curated feed's rows from the build stages (the basis of the re-pointed tests)
select
    {{ poc_series_key() }} as series_key,
    measure_key,
    geography_key,
    cast(date_key as date) as date_key,
    frequency,
    cast(value as double) as value,
    observation_status_key,
    source_system,
    block_id,
    period_label,
    gold_block
from ({{ poc_observations() }}) as observations
where frequency <> 'X'
