-- Gold: the half-yearly rows of the curated feed hold one row per series and half-year (as tests/fact_grain.sql for the
-- other frequencies; the Gold build stages through poc_observations(), the rows warehouse/facts.py writes).
select
    series_key,
    date_key,
    count(*) as rows_per_key
from (
    select
        {{ poc_series_key() }} as series_key,
        date_key
    from ({{ poc_observations() }}) as observations
    where frequency = 'S'
) as facts
group by series_key, date_key
having count(*) > 1
