-- Gold redesign P3 PR 3 (#3659, #3649; docs/model.md "Source-specific dimensions on subject facts", rule 1): the
-- dataset of a combination of gold.dim_breakdown is its block, `<source_system>:<block_id>`, or a part of that block
-- the source declares in its registration ('breakdown_dataset', macros/source_registration.sql), whose key starts
-- with `<source_system>:<block_id>:`. Any other dataset_key would key breakdown_sk outside its block. Fails on any,
-- with the datasets.
select
    source_system,
    block_id,
    dataset_key,
    count(*) as combinations
from {{ ref('poc_dim_breakdown') }}
where
    dataset_key is null
    or (
        dataset_key <> source_system || ':' || block_id
        and not starts_with(dataset_key, source_system || ':' || block_id || ':')
    )
group by source_system, block_id, dataset_key
