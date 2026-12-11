-- p7 trial: the build rows of frequency X (GUS periods the calendar cannot place)
select
    {{ poc_series_key() }} as series_key,
    source_system,
    block_id,
    gold_block,
    measure_key,
    geography_key,
    period_label,
    date_key,
    value
from ({{ poc_observations() }}) as observations
where frequency = 'X'
