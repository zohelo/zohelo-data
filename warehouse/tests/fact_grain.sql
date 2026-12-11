-- Gold: the curated feed holds one row per series and period (a duplicate means two source units mapped to one area,
-- or one series counted twice). Fails on any duplicate. The rows are those warehouse/facts.py (gold.facts) writes into
-- the subject facts as the `curated:` blocks: every Gold build stage (poc_observations()) with its series_key, less
-- GUS's periods the calendar cannot place (frequency X, facts.py UNPLACED_FREQUENCIES). Like the five frequency facts
-- this test read until P4 PR 7 (#3665), it groups every frequency but the half-year together (tests/
-- fact_grain_semiannual.sql), so an annual row that shares series_key and date_key with a monthly or quarterly row of
-- the same measure fails here although the two land in different subject facts: they would be one series in two
-- frequencies (playbook pre-PR checklist line 1). gold_stage.grain_check names the source codes per block.
select
    series_key,
    date_key,
    count(*) as rows_per_key
from (
    select
        {{ poc_series_key() }} as series_key,
        date_key
    from ({{ poc_observations() }}) as observations
    where frequency not in ('S', 'X')
) as facts
group by series_key, date_key
having count(*) > 1
