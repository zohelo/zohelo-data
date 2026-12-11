-- Dev trial (deleted before merge): build-stage rows by frequency, the input of the fact_frequencies filter.
select
    frequency,
    count(*) as observations
from ({{ poc_observations() }}) as observations
group by frequency
order by frequency
