-- Gold slots of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md
-- "Source-specific dimensions on subject facts", rules 2 and 3): one row per slot of each dataset of the block (the
-- block, or the finer part of it the source declares: gold_breakdown_combinations.sql), with the
-- dimension it holds (the build stage's dimension id: Eurostat's dimension, GUS DBW's dimension id, GUS BDL's label
-- position n<k>), its name where the source gives one (`breakdown_labels`, made per source from its code lists;
-- none for Eurostat and GUS BDL) and the conformed dimension it is promoted to (sex, age; a dimension with a row in
-- gold_stage.map_sex or map_age: `promotion`, the source's rows of both, scoped to the block where the source names
-- `<block>:<dimension>`), from `combinations` (gold_breakdown_combinations.sql). A dataset has at most eight slots
-- (the block is rejected otherwise).
with slots as (
    select
        any_value(c.source_system) as source_system,
        c.dataset_key,
        any_value(c.block_id) as block_id,
        p.slot,
        any_value(p.dimension_id) as dimension_id,
        count(distinct p.code) as codes
    from combinations as c, unnest(c.pairs) as u (p)
    group by c.dataset_key, p.slot
),

promoted_dimensions as (
    select distinct
        promoted_to,
        map_block,
        dimension_id
    from promotion
),

names as (
    select
        dimension_id,
        any_value(label) as dimension_label
    from breakdown_labels
    where kind = 'dimension'
    group by dimension_id
)

select
    s.source_system,
    s.dataset_key,
    s.block_id,
    s.slot,
    s.dimension_id,
    n.dimension_label,
    d.promoted_to,
    s.codes
from slots as s
left join names as n on s.dimension_id = n.dimension_id
left join promoted_dimensions as d
    on s.dimension_id = d.dimension_id and (d.map_block is null or d.map_block = s.block_id)
order by s.dataset_key, s.slot
