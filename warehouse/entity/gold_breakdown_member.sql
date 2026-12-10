-- Gold members of the source combination dimension of ONE block (Gold redesign P3, #3649; docs/model.md
-- "Source-specific dimensions on subject facts", rule 2): one row per code of a slot of gold.<source>_breakdown, per
-- dataset of the block (the block, or the finer part of it the source declares), from `combinations`
-- (gold_breakdown_combinations.sql), with
--   member_sk       poc_sk('breakdown_member', [source_system, dataset_key, dimension_id, code])
--   label           the build stage's label (breakdown_label_json), else the source's code list (`breakdown_labels`:
--                   Eurostat's code lists by dimension, GUS DBW's dictionary by position id, which is unique across
--                   dimensions); GUS BDL's codes are its labels
--   is_total        the code stands in a total combination, or its exact map row says `_T`
--   promoted_to     the conformed dimension of the slot (sex, age), when gold_stage.map_<dim> lists the dimension
--                   (`promotion`: the source's rows of both maps, scoped to the block where the source names
--                   `<block>:<dimension>`)
--   conformed_key, match_type   the code's row of that map as it stands (every match type: kept for browsing; only
--                   `exact` puts the key on gold.<source>_breakdown); a qualifier pair the dataset holds (Eurostat
--                   agedef=REACH) makes an exact row of the dimension it qualifies `partial` here, except a total
-- warehouse/observations.py compares these rows with the maps, so a changed map row rebuilds only the blocks that
-- hold its code.
with members as (
    select
        any_value(c.source_system) as source_system,
        c.dataset_key,
        any_value(c.block_id) as block_id,
        any_value(p.slot) as slot,
        p.dimension_id,
        p.code,
        any_value(p.label) as label,
        bool_or(c.is_total) as in_total
    from combinations as c, unnest(c.pairs) as u (p)
    group by c.dataset_key, p.dimension_id, p.code
),

promoted_dimensions as (
    select distinct
        promoted_to,
        map_block,
        dimension_id
    from promotion
),

promoted as (  -- a member of a promoted dimension, with its map row if it has one
    select
        m.dataset_key,
        m.dimension_id,
        m.code,
        d.promoted_to,
        r.conformed_key,
        r.match_type
    from members as m
    inner join promoted_dimensions as d
        on m.dimension_id = d.dimension_id and (d.map_block is null or d.map_block = m.block_id)
    left join promotion as r
        on
            d.promoted_to = r.promoted_to
            and d.dimension_id = r.dimension_id
            and d.map_block is not distinct from r.map_block
            and m.code = r.code
),

qualifiers as (  -- the dimensions a qualifier pair of the dataset makes inexact
    select distinct
        m.dataset_key,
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
    m.in_total or coalesce(p.match_type = 'exact' and p.conformed_key = '_T', false) as is_total,
    p.promoted_to,
    p.conformed_key,
    case
        when p.match_type = 'exact' and p.conformed_key <> '_T' and q.match_type is not null then q.match_type
        else p.match_type
    end as match_type
from members as m
left join promoted as p on m.dataset_key = p.dataset_key and m.dimension_id = p.dimension_id and m.code = p.code
left join names as n on m.code = n.code and (n.dimension_id is null or m.dimension_id = n.dimension_id)
left join qualifiers as q on p.dataset_key = q.dataset_key and p.promoted_to = q.promoted_to
order by m.dataset_key, m.slot, m.code
