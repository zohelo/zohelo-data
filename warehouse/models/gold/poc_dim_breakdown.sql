{# Gold source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md "Source-specific
   dimensions on subject facts", rule 2; settled choices 4 to 6 of #3649): one row per distinct breakdown of a dataset
   of the dbt Gold blocks (dataset_key: `<source_system>:<block_id>`, or the finer part of the block the source
   declares, `breakdown_dataset` in its registration: un_sdg's measure_key; block_id stays the block, the join to
   dim_dataset and dim_measure), keyed by breakdown_sk (poc_breakdown_key, macros/poc_keys.sql: the per-block tables'
   key over the dataset key), with the codes of its slots in the dataset's own dimension order
   (gold.dim_breakdown_slot names each slot's dimension), the label where the build stage gives one, the conformed
   sex and age keys (`_Z` no such slot, `_T` the source's total, `_X` a code without an exact map row; the
   per-measure absent rule of PR 4) and the total flag. A dataset without breakdowns has one row, the "none"
   combination (no slot). gold.dim_series carries breakdown_sk; the generic facts do not (they retire in P4). The
   47 per-block sources have their own gold.<source>_breakdown tables, never unioned with this one (architect
   decision on the start-of-P3 probe). CTEs: macros/poc_breakdown.sql. Incremental per Gold block like dim_series
   (macros/poc_incremental.sql); every column is cast to its type. #}
{{
    config(
        alias='dim_breakdown',
        materialized='incremental',
        incremental_strategy='gold_blocks',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('poc_dim_breakdown'),
    )
}}
with {{ poc_breakdown_ctes() }},

slot_codes as (  -- a breakdown names a dimension once, so each slot has at most one pair per combination
    select
        p.combo_id,
        cast(max(p.code) filter (where p.slot = 1) as varchar) as slot_1_code,
        cast(max(p.label) filter (where p.slot = 1) as varchar) as slot_1_label,
        cast(max(p.code) filter (where p.slot = 2) as varchar) as slot_2_code,
        cast(max(p.label) filter (where p.slot = 2) as varchar) as slot_2_label,
        cast(max(p.code) filter (where p.slot = 3) as varchar) as slot_3_code,
        cast(max(p.label) filter (where p.slot = 3) as varchar) as slot_3_label,
        cast(max(p.code) filter (where p.slot = 4) as varchar) as slot_4_code,
        cast(max(p.label) filter (where p.slot = 4) as varchar) as slot_4_label,
        cast(max(p.code) filter (where p.slot = 5) as varchar) as slot_5_code,
        cast(max(p.label) filter (where p.slot = 5) as varchar) as slot_5_label,
        cast(max(p.code) filter (where p.slot = 6) as varchar) as slot_6_code,
        cast(max(p.label) filter (where p.slot = 6) as varchar) as slot_6_label,
        cast(max(p.code) filter (where p.slot = 7) as varchar) as slot_7_code,
        cast(max(p.label) filter (where p.slot = 7) as varchar) as slot_7_label,
        cast(max(p.code) filter (where p.slot = 8) as varchar) as slot_8_code,
        cast(max(p.label) filter (where p.slot = 8) as varchar) as slot_8_label,
        count(*) as pairs
    from slotted as p
    group by p.combo_id
)

select
    cast(c.breakdown_sk as bigint) as breakdown_sk,
    cast(c.source_system as varchar) as source_system,
    cast(c.dataset_key as varchar) as dataset_key,
    cast(c.block_id as varchar) as block_id,
    s.slot_1_code,
    s.slot_1_label,
    s.slot_2_code,
    s.slot_2_label,
    s.slot_3_code,
    s.slot_3_label,
    s.slot_4_code,
    s.slot_4_label,
    s.slot_5_code,
    s.slot_5_label,
    s.slot_6_code,
    s.slot_6_label,
    s.slot_7_code,
    s.slot_7_label,
    s.slot_8_code,
    s.slot_8_label,
    cast(c.sex_key as varchar) as sex_key,
    cast({{ poc_sk('sex', ['c.sex_key']) }} as bigint) as sex_sk,
    cast(c.age_key as varchar) as age_key,
    cast({{ poc_sk('age', ['c.age_key']) }} as bigint) as age_sk,
    cast(c.is_total as boolean) as is_total,
    cast(c.gold_block as varchar) as gold_block
from combinations as c
left join slot_codes as s on c.combo_id = s.combo_id
