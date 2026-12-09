-- Gold redesign P3 PR 3 (#3659; docs/model.md "Source-specific dimensions on subject facts", rule 3): a dataset of the
-- dbt sources has at most eight breakdown dimensions, the slot columns of gold.dim_breakdown (slot_1_code …
-- slot_8_code). A slot above eight holds codes that dim_breakdown cannot show. Fails on any, with the dataset's
-- dimensions.
select
    dataset_key,
    max(slot) as slots,
    list(dimension_id order by slot) as dimensions
from {{ ref('poc_dim_breakdown_slot') }}
group by dataset_key
having max(slot) > 8
