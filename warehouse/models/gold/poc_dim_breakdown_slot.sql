{# Gold slots of the source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md
   "Source-specific dimensions on subject facts", rule 2): one row per slot of a dataset of gold.dim_breakdown
   (dataset_key, slot; the dataset is the block or the part of it the source declares, as there), with the dimension it holds (the build stage's breakdown key), its name (none: the dbt build
   stages name codes, not dimensions; null), the conformed dimension it is promoted to (sex, age: a dimension with a
   row in gold_stage.map_sex or map_age, by its id or `<block_id>:<id>`) and its number of codes. Slots follow the
   dataset's own order (the first position the dimension stands in its breakdowns, then the id), as the per-block
   gold.<source>_breakdown_slot. gold.dim_breakdown has eight slot columns: a dataset with more slots fails the test
   dim_breakdown_slots (tests/dim_breakdown_slots.sql); a slot code without its slot row fails
   dim_breakdown_slot_orphans. CTEs: macros/poc_breakdown.sql. Incremental per Gold block like dim_series. #}
{{
    config(
        alias='dim_breakdown_slot',
        materialized='incremental',
        incremental_strategy='gold_blocks',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('poc_dim_breakdown_slot'),
    )
}}
with {{ poc_breakdown_ctes() }},

promoted_slots as (  -- a dimension in both maps gives two rows and fails the unique test on dataset_key, slot
    select distinct
        gold_block,
        dataset_key,
        dimension_id,
        promoted_to
    from promoted_dimensions
)

select
    cast(s.source_system as varchar) as source_system,
    cast(s.dataset_key as varchar) as dataset_key,
    cast(s.block_id as varchar) as block_id,
    cast(s.slot as bigint) as slot,
    cast(s.dimension_id as varchar) as dimension_id,
    cast(null as varchar) as dimension_label,
    cast(d.promoted_to as varchar) as promoted_to,
    cast(s.codes as bigint) as codes,
    cast(s.gold_block as varchar) as gold_block
from slots as s
left join promoted_slots as d
    on
        s.gold_block = d.gold_block
        and s.dataset_key = d.dataset_key
        and s.dimension_id = d.dimension_id
