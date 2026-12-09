-- Gold members of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md
-- "Source-specific dimensions on subject facts", rule 2): one row per code of a slot of gold.<source>_breakdown,
-- from `combinations` (gold_breakdown_combinations.sql), with
--   member_sk       poc_sk('breakdown_member', [source_system, dataset_key, dimension_id, code])
--   label           the build stage's label (breakdown_label_json), else the source's code list (`breakdown_labels`:
--                   Eurostat's code lists by dimension, GUS DBW's dictionary by position id, which is unique across
--                   dimensions); GUS BDL's codes are its labels
--   is_total        the code stands in a total combination, or its exact map row says `_T`
--   promoted_to     the conformed dimension of the slot (sex, age), when gold_stage.map_<dim> lists the dimension
--   conformed_key, match_type   the code's row of that map as it stands (every match type: kept for browsing; only
--                   `exact` puts the key on gold.<source>_breakdown); a qualifier pair the block holds (Eurostat
--                   agedef=REACH) makes an exact row of the dimension it qualifies `partial` here, except a total
-- warehouse/observations.py compares these rows with the maps, so a changed map row rebuilds only the blocks that
-- hold its code.
with members as (
    select
        any_value(c.source_system) as source_system,
        any_value(c.dataset_key) as dataset_key,
        any_value(c.block_id) as block_id,
        any_value(p.slot) as slot,
        p.dimension_id,
        p.code,
        any_value(p.label) as label,
        bool_or(c.is_total) as in_total,
        any_value(p.promoted_to) as promoted_to,
        any_value(p.conformed_key) as conformed_key,
        any_value(p.match_type) as match_type
    from combinations as c, unnest(c.pairs) as u (p)
    group by p.dimension_id, p.code
),

qualifiers as (  -- the dimensions a qualifier pair of the block makes inexact
    select distinct
        q.promoted_to,
        q.match_type
    from members as m
    inner join qualifier as q on m.dimension_id = q.dimension_id and m.code = q.code
),

names as (
    select
        dimension_id,
        code,
        any_value(label) as label
    from breakdown_labels
    where kind = 'code'
    group by dimension_id, code
)

select
    cast(
        cast(
            cast(
                '0x'
                || substr(md5('breakdown_member|' || m.source_system || '|' || m.dataset_key || '|' || m.dimension_id
                || '|' || m.code), 1, 16) as ubigint
            ) as bit
        ) as bigint
    ) as member_sk,
    m.source_system,
    m.dataset_key,
    m.block_id,
    m.slot,
    m.dimension_id,
    m.code,
    coalesce(m.label, n.label) as label,
    m.in_total or coalesce(m.match_type = 'exact' and m.conformed_key = '_T', false) as is_total,
    m.promoted_to,
    m.conformed_key,
    case
        when m.match_type = 'exact' and m.conformed_key <> '_T' and q.match_type is not null then q.match_type
        else m.match_type
    end as match_type
from members as m
left join names as n on m.code = n.code and (n.dimension_id is null or m.dimension_id = n.dimension_id)
left join qualifiers as q on m.promoted_to = q.promoted_to
order by m.slot, m.code
