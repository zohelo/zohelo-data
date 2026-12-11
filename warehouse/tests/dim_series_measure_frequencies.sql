{{ config(severity='warn') }}
-- Gold redesign P3 PR 3 (#3659, #3649): a series of gold.dim_series has one frequency, the smallest of the frequencies
-- it stands in (poc_dim_series.sql), and measure_dimensions takes a measure's time members from
-- gold.dim_measure.frequencies. Lists the measures whose series stand in more than one frequency (the same series_key
-- in two frequencies of the curated feed: the Gold build stages of a frequency with a fact word, below, which
-- warehouse/facts.py writes into the subject facts; until P4 PR 7, #3665, two of the five frequency facts), with how
-- many series and which frequencies: dim_series shows only one frequency of those series. Warns on any.
-- The frequencies are those with a fact word (ops/gold_shape.yaml subject_fact_frequencies, kept equal by repo_check
-- `gold shape`): the rows warehouse/facts.py places in a subject fact. That leaves out GUS's periods the calendar
-- cannot place (X) and takes W and H, which the five retired facts (A, S, Q, M, D) never held; facts.py writes
-- them (no build stage has W or H rows on 11 Dec 2026, Dev run 48752037418).
{% set fact_frequencies = ['A', 'S', 'Q', 'M', 'W', 'D', 'H'] %}
with facts as (
    select distinct
        {{ poc_series_key() }} as series_key,
        measure_key,
        frequency
    from ({{ poc_observations() }}) as observations
    where frequency in ('{{ fact_frequencies | join("', '") }}')
),

series as (
    select
        series_key,
        measure_key,
        list(distinct frequency order by frequency) as frequencies
    from facts
    group by series_key, measure_key
    having count(distinct frequency) > 1
)

select
    measure_key,
    count(*) as series,
    list(distinct array_to_string(frequencies, '|') order by array_to_string(frequencies, '|')) as frequencies
from series
group by measure_key
