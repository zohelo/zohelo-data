-- Gold redesign P3 PR 3 (#3659): a breakdown text of the build stages that names one dimension twice. DuckDB's
-- JSON-to-MAP cast in poc_breakdown_pairs() returns NULL for it instead of failing, so such a series would silently
-- get the "none" combination (no slots, `_Z` keys, `{}` in kpi.rows); the per-block build rejects the same text.
-- Fails on any.
with observations as ({{ poc_observations() }}),

texts as (
    select distinct
        source_system,
        block_id,
        breakdown_json
    from observations
    where breakdown_json is not null and breakdown_json <> '{}'
)

select
    source_system,
    block_id,
    breakdown_json
from texts
where json_transform(breakdown_json, '"MAP(VARCHAR, VARCHAR)"') is null
