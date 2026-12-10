{# Gold redesign P4 (#3665 choice 4, cross-feed collision rule): a curated hand key never ends `@<frequency>`. A
   subject fact holds the curated feed (curated:<block model>) and the per-block feed (rule:<source>:<block>) of one
   dataset side by side; every rule key ends `@<frequency>` (warehouse/observations.py rejects a block whose key does
   not), so a hand key without that end can never share a series_key with a rule key. Fails on any curated measure
   (gold.dim_measure: the dbt build stages) whose key ends `@` and a frequency code. #}
select
    measure_key,
    source_system,
    block_id
from {{ ref('poc_dim_measure') }}
where regexp_matches(measure_key, '@[A-Z]$')
