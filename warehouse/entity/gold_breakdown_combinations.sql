-- Source combination dimension of ONE block, step 1 (Gold redesign P3, #3649; docs/model.md "Source-specific
-- dimensions on subject facts"): one row per distinct breakdown of the block's build stage (`build`), the input of
-- gold_series.sql and of the three tables gold_breakdown.sql, gold_breakdown_slot.sql and gold_breakdown_member.sql.
-- Kept by warehouse/observations.py as a local file of the block; never uploaded. Relations:
--   build       the block's build stage (the common observation shape)
--   promotion   the source's rows of gold_stage.map_sex and map_age (promoted_to sex | age, map_block: the
--               block a row is scoped to, GUS BDL `<subgroup>:n<k>`, else null; dimension_id, code,
--               conformed_key, match_type)
--   qualifier   pairs that make an exact promotion of another dimension inexact in the combinations that hold
--               them (Eurostat agedef=REACH: an age reached during the year, not completed age; #3649)
-- Columns:
--   pairs          the breakdown's (dimension id, code) pairs in the order the build stage writes them, each with
--                  its slot (1 to 8: the block's dimensions ordered by their first position, then by id), the
--                  label the build stage gives (breakdown_label_json; null when it gives none) and its promotion
--   canonical      the pairs sorted by dimension id (then code), written `dim=code`, joined by `;`, with `\`, `;`
--                  and `=` escaped by a backslash; '' for a series without breakdown (the "none" row)
--   breakdown_sk   poc_sk('breakdown', [source_system, dataset_key, canonical]) (macros/poc_keys.sql); dataset_key
--                  = `<source_system>:<block_id>`
--   sex_key, age_key   the conformed key: `_Z` when the block has no slot of that dimension, else the key of the
--                  slot's code when its map row is `exact`, `_X` when it is not (no row, another match type, two
--                  slots that disagree, or a qualifier pair in the combination, which leaves a total `_T`);
--                  `<dim>_match` says which (exact, broader, narrower, partial, unmapped, conflict; none: no slot)
--   is_total       every row of the combination is a total series
-- warehouse/observations.py rejects the block when two breakdowns give one breakdown_sk (the key must be as fine
-- as the breakdown that series_key holds), a pair has no code or no dimension id, a dimension id repeats in one
-- breakdown, or the block has more than eight breakdown dimensions.
with combos as (
    select
        breakdown_json,
        any_value(source_system) as source_system,
        any_value(block_id) as block_id,
        any_value(breakdown_label_json) as label_json,
        bool_and(is_total) as is_total
    from build
    group by breakdown_json
),

block as (
    select
        any_value(source_system) as source_system,
        any_value(block_id) as block_id
    from combos
),

pairs as (
    select
        c.breakdown_json,
        e.key as dimension_id,
        e.value ->> '$' as code,
        row_number() over (partition by c.breakdown_json order by e.id) as position
    from combos as c, json_each(c.breakdown_json) as e
),

labels as (
    select
        c.breakdown_json,
        e.key as dimension_id,
        any_value(e.value ->> '$') as label
    from combos as c, json_each(c.label_json) as e
    where c.label_json is not null
    group by c.breakdown_json, e.key
),

slots as (  -- the block's dimensions in the order they first stand, then by id
    select
        dimension_id,
        row_number() over (order by min(position), dimension_id) as slot
    from pairs
    group by dimension_id
),

promoted_dimensions as (
    select distinct
        promoted_to,
        map_block,
        dimension_id
    from promotion
),

promoted as (  -- a pair of a promoted dimension, with its map row if it has one
    select
        p.breakdown_json,
        p.dimension_id,
        p.code,
        d.promoted_to,
        m.conformed_key,
        m.match_type
    from pairs as p
    cross join block as b
    inner join promoted_dimensions as d
        on p.dimension_id = d.dimension_id and (d.map_block is null or d.map_block = b.block_id)
    left join promotion as m
        on
            d.promoted_to = m.promoted_to
            and d.dimension_id = m.dimension_id
            and d.map_block is not distinct from m.map_block
            and p.code = m.code
),

qualified as (  -- combinations holding a qualifier pair, by the dimension it qualifies
    select distinct
        p.breakdown_json,
        q.promoted_to,
        q.match_type
    from pairs as p
    inner join qualifier as q on p.dimension_id = q.dimension_id and p.code = q.code
),

conformed as (
    select
        breakdown_json,
        promoted_to,
        count(*) filter (where match_type is distinct from 'exact') as inexact,
        list_distinct(
            coalesce(list(conformed_key) filter (where match_type = 'exact' and conformed_key <> '_T'), [])
        ) as keys,
        min(match_type) filter (where match_type is distinct from 'exact') as other_type,
        count(*) filter (where match_type is null) as unmapped
    from promoted
    group by breakdown_json, promoted_to
),

conformed_keys as (
    select
        c.breakdown_json,
        c.promoted_to,
        case
            when c.inexact > 0 or len(c.keys) > 1 then '_X'
            when len(c.keys) = 0 then '_T'  -- the source's total, whatever the qualifier
            when q.promoted_to is not null then '_X'
            else c.keys[1]
        end as conformed_key,
        case
            when c.unmapped > 0 then 'unmapped'
            when c.inexact > 0 then c.other_type
            when len(c.keys) > 1 then 'conflict'
            when len(c.keys) = 0 then 'exact'
            when q.promoted_to is not null then q.match_type
            else 'exact'
        end as match_type
    from conformed as c
    left join qualified as q on c.breakdown_json = q.breakdown_json and c.promoted_to = q.promoted_to
),

pair_lists as (
    select
        p.breakdown_json,
        list(
            {
                'slot': s.slot,
                'dimension_id': p.dimension_id,
                'code': p.code,
                'label': l.label,
                'promoted_to': m.promoted_to,
                'conformed_key': m.conformed_key,
                'match_type': m.match_type
            }
            order by p.position
        ) as pairs,
        array_to_string(
            list_transform(
                list_sort(list({ 'd': p.dimension_id, 'c': p.code })),
                lambda x: replace(replace(replace(x.d, '\', '\\'), ';', '\;'), '=', '\=')  -- noqa: RF02
                || '='
                || replace(replace(replace(x.c, '\', '\\'), ';', '\;'), '=', '\=')  -- noqa: RF02
            ),
            ';'
        ) as canonical,
        count(*) filter (where p.code is null or coalesce(p.dimension_id, '') = '') as bad_pairs,
        count(*) - count(distinct p.dimension_id) as repeated_dimensions
    from pairs as p
    inner join slots as s on p.dimension_id = s.dimension_id
    left join labels as l on p.breakdown_json = l.breakdown_json and p.dimension_id = l.dimension_id
    left join promoted as m on p.breakdown_json = m.breakdown_json and p.dimension_id = m.dimension_id
    group by p.breakdown_json
)

select
    c.source_system,
    c.block_id,
    c.source_system || ':' || c.block_id as dataset_key,
    c.breakdown_json,
    coalesce(l.pairs, []) as pairs,
    coalesce(l.canonical, '') as canonical,
    cast(
        cast(
            cast(
                '0x'
                || substr(
                    md5(
                        'breakdown|' || c.source_system || '|' || c.source_system || ':' || c.block_id || '|'
                        || coalesce(l.canonical, '')
                    ),
                    1,
                    16
                ) as ubigint
            ) as bit
        ) as bigint
    ) as breakdown_sk,
    coalesce(sx.conformed_key, '_Z') as sex_key,
    coalesce(sx.match_type, 'none') as sex_match,
    coalesce(ag.conformed_key, '_Z') as age_key,
    coalesce(ag.match_type, 'none') as age_match,
    c.is_total,
    coalesce(l.bad_pairs, 0) as bad_pairs,
    coalesce(l.repeated_dimensions, 0) as repeated_dimensions,
    (select count(*) from slots) as slots
from combos as c
left join pair_lists as l on c.breakdown_json = l.breakdown_json
left join conformed_keys as sx on c.breakdown_json = sx.breakdown_json and sx.promoted_to = 'sex'
left join conformed_keys as ag on c.breakdown_json = ag.breakdown_json and ag.promoted_to = 'age'
