-- Gold: the curated feed holds one row per series and period (a duplicate means two source units mapped to one area,
-- or one series counted twice). Fails on any duplicate. The rows are those warehouse/facts.py (gold.facts) writes into
-- the subject facts as the `curated:` blocks: every Gold build stage (poc_observations()) with its series_key, of a
-- frequency with a fact word (below). Like the five frequency facts
-- this test read until P4 PR 7 (#3665), it groups every frequency but the half-year together (tests/
-- fact_grain_semiannual.sql), so an annual row that shares series_key and date_key with a monthly or quarterly row of
-- the same measure fails here although the two land in different subject facts: they would be one series in two
-- frequencies (playbook pre-PR checklist line 1). gold_stage.grain_check names the source codes per block.
-- The frequencies are those with a fact word (ops/gold_shape.yaml subject_fact_frequencies, kept equal by repo_check
-- `gold shape`): the rows warehouse/facts.py places in a subject fact. That leaves out GUS's periods the calendar
-- cannot place (X) and takes W and H, which the five retired facts (A, S, Q, M, D) never held; facts.py writes
-- them (no build stage has W or H rows on 11 Dec 2026, Dev run 48752037418).
{% set fact_frequencies = ['A', 'S', 'Q', 'M', 'W', 'D', 'H'] %}
select
    series_key,
    date_key,
    count(*) as rows_per_key
from (
    select
        {{ poc_series_key() }} as series_key,
        date_key
    from ({{ poc_observations() }}) as observations
    where frequency in ('{{ fact_frequencies | join("', '") }}') and frequency <> 'S'
) as facts
group by series_key, date_key
having count(*) > 1
