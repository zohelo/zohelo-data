-- Gold slots of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md
-- "Source-specific dimensions on subject facts", rule 2): one row per slot of gold.<source>_breakdown, with the
-- dimension it holds (the build stage's dimension id: Eurostat's dimension, GUS DBW's dimension id, GUS BDL's label
-- position n<k>), its name where the source gives one (`breakdown_labels`, made per source from its code lists;
-- none for Eurostat and GUS BDL) and the conformed dimension it is promoted to (sex, age; a dimension with a row in
-- gold_stage.map_sex or map_age), from `combinations` (gold_breakdown_combinations.sql). A block has at most eight
-- slots (rejected otherwise).
with slots as (
    select
        any_value(c.source_system) as source_system,
        any_value(c.dataset_key) as dataset_key,
        any_value(c.block_id) as block_id,
        p.slot,
        any_value(p.dimension_id) as dimension_id,
        any_value(p.promoted_to) as promoted_to,
        count(distinct p.code) as codes
    from combinations as c, unnest(c.pairs) as u (p)
    group by p.slot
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
    s.promoted_to,
    s.codes
from slots as s
left join names as n on s.dimension_id = n.dimension_id
order by s.slot
