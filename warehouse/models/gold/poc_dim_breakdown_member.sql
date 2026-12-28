{# Gold members of the source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md
   "Source-specific dimensions on subject facts", rule 2): one row per code of a slot of a dataset of
   gold.dim_breakdown (dataset_key as there: the block, or the part of it the source declares), as the per-block
   gold.<source>_breakdown_member:
     member_sk       poc_sk('breakdown_member', [source_system, dataset_key, dimension_id, code])
     label           the build stage's label of the code, where it gives one (its newest)
     is_total        the code stands in a total combination, or its exact map row says `_T`
     promoted_to     the conformed dimension of the slot (sex, age), when gold_stage.map_<dim> lists the dimension
     conformed_key, match_type   the code's row of that map as it stands (every match type, for browsing; only
                     `exact` puts the key on gold.dim_breakdown)
   The member bridge (breakdown_sk, member_sk) is deferred until a reader needs it. CTEs: macros/poc_breakdown.sql.
     is_matched      for a member of a promoted dimension: false when its map has no row or one with `unmapped`,
                     else true; empty for the other codes
     is_inferred     true while the source gives no name for the code (the label is empty): a placeholder, which
                     gets its name when the name comes, with the same member_sk
   Incremental per Gold block like dim_series. #}
{{
    config(
        alias='dim_breakdown_member',
        materialized='incremental',
        incremental_strategy='gold_blocks',
        on_schema_change='fail',
        full_refresh=poc_block_full_refresh('poc_dim_breakdown_member'),
    )
}}
with {{ poc_breakdown_ctes() }},

members as (  -- the code's label in the combination with the newest observation (a renamed code: its newest name)
    select
        gold_block,
        dataset_key,
        source_system,
        block_id,
        slot,
        dimension_id,
        code,
        struct_extract(max({ 'd': last_date, 'l': label }) filter (where label is not null), 'l') as label,
        bool_or(is_total) as in_total
    from slotted
    group by gold_block, dataset_key, source_system, block_id, slot, dimension_id, code
),

member_promotion as (  -- a member of a promoted dimension, with its map row if it has one
    select
        m.gold_block,
        m.dataset_key,
        m.dimension_id,
        m.code,
        d.promoted_to,
        r.conformed_key,
        r.match_type
    from members as m
    inner join promoted_dimensions as d
        on
            m.gold_block = d.gold_block
            and m.dataset_key = d.dataset_key
            and m.dimension_id = d.dimension_id
    left join promotion as r
        on
            d.promoted_to = r.promoted_to
            and d.source_system = r.source_system
            and d.source_dimension = r.source_dimension
            and m.code = r.code
)

select
    cast(
        {{ poc_sk('breakdown_member', ['m.source_system', 'm.dataset_key', 'm.dimension_id', 'm.code']) }} as bigint
    ) as member_sk,
    cast(m.source_system as varchar) as source_system,
    cast(m.dataset_key as varchar) as dataset_key,
    cast(m.block_id as varchar) as block_id,
    cast(m.slot as bigint) as slot,
    cast(m.dimension_id as varchar) as dimension_id,
    cast(m.code as varchar) as code,
    cast(m.label as varchar) as label,
    cast(m.in_total or coalesce(p.match_type = 'exact' and p.conformed_key = '_T', false) as boolean) as is_total,
    cast(p.promoted_to as varchar) as promoted_to,
    cast(p.conformed_key as varchar) as conformed_key,
    cast(p.match_type as varchar) as match_type,
    cast(m.gold_block as varchar) as gold_block,
    cast(
        case when p.promoted_to is null then null else coalesce(p.match_type, 'unmapped') <> 'unmapped' end as boolean
    ) as is_matched,
    cast(m.label is null as boolean) as is_inferred
from members as m
left join member_promotion as p
    on
        m.gold_block = p.gold_block
        and m.dataset_key = p.dataset_key
        and m.dimension_id = p.dimension_id
        and m.code = p.code
