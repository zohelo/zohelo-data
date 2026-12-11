-- Gold: the column tests of the five frequency facts (not_null series_key, date_key, value; relationships to
-- dim_series, dim_calendar, dim_observation_status), kept after P4 PR 7 (#3665) retired them, over the rows
-- warehouse/facts.py writes as the `curated:` blocks of the subject facts: the Gold build stages (poc_observations())
-- of a frequency with a fact word (below). The subject facts' own tests (models/gold/facts/_facts.yml) run only when
-- the facts are selected, which the scheduled build never does (warehouse/changed.py, gold_external). One row per
-- fault and key, with the fault named.
-- The frequencies are those with a fact word (ops/gold_shape.yaml subject_fact_frequencies, kept equal by repo_check
-- `gold shape`): the rows warehouse/facts.py places in a subject fact. That leaves out GUS's periods the calendar
-- cannot place (X) and takes W and H, which the five retired facts (A, S, Q, M, D) never held; facts.py writes
-- them (no build stage has W or H rows on 11 Dec 2026, Dev run 48752037418).
{% set fact_frequencies = ['A', 'S', 'Q', 'M', 'W', 'D', 'H'] %}
with facts as (
    select
        {{ poc_series_key() }} as series_key,
        date_key,
        value,
        observation_status_key,
        source_system,
        gold_block
    from ({{ poc_observations() }}) as observations
    where frequency in ('{{ fact_frequencies | join("', '") }}')
),

faults as (
    select 'series_key is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.series_key is null
    union all
    select 'date_key is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.date_key is null
    union all
    select 'value is null' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    where f.value is null
    union all
    select 'series_key not in dim_series' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_series') }} as s on f.series_key = s.series_key
    where f.series_key is not null and s.series_key is null
    union all
    select 'date_key not in dim_calendar' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_calendar') }} as c on f.date_key = c.date_key
    where f.date_key is not null and c.date_key is null
    union all
    select 'observation_status_key not in dim_observation_status' as fault, f.gold_block, f.series_key, f.date_key
    from facts as f
    left join {{ ref('poc_dim_observation_status') }} as o on f.observation_status_key = o.observation_status_key
    where f.observation_status_key is not null and o.observation_status_key is null
)

select * from faults
