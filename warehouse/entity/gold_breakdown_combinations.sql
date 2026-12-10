-- Source combination dimension of ONE block, step 1 (Gold redesign P3, #3649; docs/model.md "Source-specific
-- dimensions on subject facts"): one row per distinct breakdown of each dataset of the block's build stage (`build`),
-- the input of gold_series.sql, gold_observations.sql and of the three tables gold_breakdown.sql,
-- gold_breakdown_slot.sql and gold_breakdown_member.sql. The dataset (rule 1) is the block, `<source_system>:<block_id>`,
-- or the finer part of it the source declares (`breakdown_dataset` under gold_observations in its
-- ingestion/sources/<source>.yaml: an expression over the build stage's columns, constant within a series, whose value
-- starts with `<source_system>:<block_id>:`); warehouse/observations.py puts it in place of the marked expression
-- (`/* breakdown_dataset */`, here and in gold_series.sql and gold_observations.sql; for a source that declares none,
-- the block's key as a literal). Slots, the conformed keys' absent rule and the checks below are per dataset.
-- Kept by warehouse/observations.py as a local file of the block; never uploaded. Relations:
--   build       the block's build stage (the common observation shape)
--   promotion   the source's rows of gold_stage.map_sex and map_age (promoted_to sex | age, map_block: the
--               block a row is scoped to, GUS BDL `<subgroup>:n<k>`, else null; dimension_id, code,
--               conformed_key, match_type)
--   qualifier   pairs that make an exact promotion of another dimension inexact in the combinations that hold
--               them (Eurostat agedef=REACH: an age reached during the year, not completed age; #3649)
-- Columns:
--   dataset_key    the breakdown's dataset (above)
--   pairs          the breakdown's (dimension id, code) pairs ordered by slot (1 to 8: the dataset's dimensions
--                  ordered by their first position, then by id), each with the label the build stage gives
--                  (breakdown_label_json; null when it gives none). Only what differs per combination is kept, so
--                  the largest datasets fit the worker (Eurostat NAIO_10_FCP_*: 11 M combinations); the slot and
--                  member tables join the maps again for the promotion of a dimension and a code
--   canonical      the pairs sorted by dimension id (then code), written `dim=code`, joined by `;`, with `\`, `;`
--                  and `=` escaped by a backslash; '' for a series without breakdown (the "none" row)
--   breakdown_sk   poc_sk('breakdown', [source_system, dataset_key, canonical]) (macros/poc_keys.sql)
--   sex_key, age_key   the conformed key: `_Z` when the dataset has no slot of that dimension, or the combination
--                  has no pair of it and none of its measures is broken down by it (a dbt table holding several
--                  indicators: UNESCO UIS EXPGDP.TOT beside the indicators by sex); `_T` for a combination without
--                  a pair of it whose measure the dataset breaks down by it in other combinations (the source's total
--                  over it, as a GUS BDL row whose labels stop above that level); else the key of the slot's code
--                  when its map row is `exact`, `_X` when it is not (no row, another match type, two slots that
--                  disagree, or a qualifier pair in the combination, which leaves a total `_T`); `<dim>_match` says
--                  which (exact, broader, narrower, partial, unmapped, conflict; absent: the total without a pair;
--                  none: `_Z`)
--   is_total       every row of the combination is a total series
--   slots          the breakdown dimensions of the dataset
--   bad_dataset    the dataset key is null or neither the block's key nor `<source_system>:<block_id>:...`
-- warehouse/observations.py rejects the block when two breakdowns give one breakdown_sk (the key must be as fine
-- as the breakdown that series_key holds), a pair has no code or no dimension id, a dimension id repeats in one
-- breakdown, a dataset has more than eight breakdown dimensions, or a dataset key is bad.
with block as (
    select
        any_value(source_system) as source_system,
        any_value(block_id) as block_id
    from build
),

combos as materialized (  -- grouped by the keys alone: an any_value() of text here costs ten times the grouping
    select
        (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key,
        breakdown_json,
        bool_and(is_total) as is_total,
        row_number() over () as combo_id  -- a small key for the steps below, so the breakdown text is joined once
    from build
    group by dataset_key, breakdown_json
),

label_texts as (  -- breakdown_label_json, where the build stage gives one (GUS BDL)
    select
        breakdown_json,
        any_value(breakdown_label_json) as label_json
    from build
    where breakdown_label_json is not null
    group by breakdown_json
),

pairs as (
    select
        c.combo_id,
        c.dataset_key,
        e.key as dimension_id,
        e.value ->> '$' as code,
        row_number() over (partition by c.combo_id order by e.id) as position
    from combos as c, json_each(c.breakdown_json) as e
),

labels as (
    select
        c.combo_id,
        e.key as dimension_id,
        any_value(e.value ->> '$') as label
    from combos as c
    inner join label_texts as t on c.breakdown_json = t.breakdown_json,
        json_each(t.label_json) as e
    group by c.combo_id, e.key
),

slots as (  -- each dataset's dimensions in the order they first stand, then by id
    select
        dataset_key,
        dimension_id,
        row_number() over (partition by dataset_key order by min(position), dimension_id) as slot
    from pairs
    group by dataset_key, dimension_id
),

slot_counts as (
    select
        dataset_key,
        count(*) as slots
    from slots
    group by dataset_key
),

promoted_dimensions as (  -- each dataset's dimensions that a map promotes
    select distinct
        s.dataset_key,
        d.promoted_to,
        d.map_block,
        d.dimension_id
    from promotion as d
    cross join block as b
    inner join slots as s on d.dimension_id = s.dimension_id
    where d.map_block is null or d.map_block = b.block_id
),

promoted as (  -- a pair of a promoted dimension, with its map row if it has one
    select
        p.combo_id,
        p.dimension_id,
        p.code,
        d.promoted_to,
        m.conformed_key,
        m.match_type
    from pairs as p
    inner join promoted_dimensions as d on p.dataset_key = d.dataset_key and p.dimension_id = d.dimension_id
    left join promotion as m
        on
            d.promoted_to = m.promoted_to
            and d.dimension_id = m.dimension_id
            and d.map_block is not distinct from m.map_block
            and p.code = m.code
),

qualified as (  -- combinations holding a qualifier pair, by the dimension it qualifies
    select distinct
        p.combo_id,
        q.promoted_to,
        q.match_type
    from pairs as p
    inner join qualifier as q on p.dimension_id = q.dimension_id and p.code = q.code
),

conformed as (
    select
        combo_id,
        promoted_to,
        count(*) filter (where match_type is distinct from 'exact') as inexact,
        list_distinct(
            coalesce(list(conformed_key) filter (where match_type = 'exact' and conformed_key <> '_T'), [])
        ) as keys,
        min(match_type) filter (where match_type is distinct from 'exact') as other_type,
        count(*) filter (where match_type is null) as unmapped
    from promoted
    group by combo_id, promoted_to
),

conformed_keys as (
    select
        c.combo_id,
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
    left join qualified as q on c.combo_id = q.combo_id and c.promoted_to = q.promoted_to
),

absent as (  -- combinations without a pair of a promoted dimension their dataset has
    select
        c.combo_id,
        c.dataset_key,
        c.breakdown_json,
        d.promoted_to
    from combos as c
    inner join (select distinct dataset_key, promoted_to from promoted_dimensions) as d
        on c.dataset_key = d.dataset_key
    anti join conformed_keys as f on c.combo_id = f.combo_id and d.promoted_to = f.promoted_to
),

absent_measures as (  -- the measures such a combination stands in (few rows: most blocks have none)
    select distinct
        a.combo_id,
        a.dataset_key,
        a.promoted_to,
        b.measure_key
    from (
        select
            (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key,
            breakdown_json,
            measure_key
        from build
    ) as b
    inner join absent as a on b.dataset_key = a.dataset_key and b.breakdown_json = a.breakdown_json
),

measures_with_dimension as (  -- of those measures, the ones that also stand in a combination with a pair of it
    select distinct
        m.dataset_key,
        m.promoted_to,
        m.measure_key
    from (select distinct dataset_key, promoted_to, measure_key from absent_measures) as m
    inner join (
        select
            (/* breakdown_dataset */ source_system || ':' || block_id) as dataset_key,
            breakdown_json,
            measure_key
        from build
    ) as b on m.dataset_key = b.dataset_key and m.measure_key = b.measure_key
    anti join absent as a
        on b.dataset_key = a.dataset_key and b.breakdown_json = a.breakdown_json and m.promoted_to = a.promoted_to
),

absent_totals as (  -- the source's total over the dimension: the combination of a measure broken down by it
    select distinct
        a.combo_id,
        a.promoted_to
    from absent_measures as a
    inner join measures_with_dimension as m
        on a.dataset_key = m.dataset_key and a.promoted_to = m.promoted_to and a.measure_key = m.measure_key
),

pair_lists as (
    select
        p.combo_id,
        list_sort(list({ 'slot': s.slot, 'dimension_id': p.dimension_id, 'code': p.code, 'label': l.label }))
            as pairs,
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
    inner join slots as s on p.dataset_key = s.dataset_key and p.dimension_id = s.dimension_id
    left join labels as l on p.combo_id = l.combo_id and p.dimension_id = l.dimension_id
    group by p.combo_id
)

select
    b.source_system,
    b.block_id,
    c.dataset_key,
    c.breakdown_json,
    coalesce(l.pairs, []) as pairs,
    coalesce(l.canonical, '') as canonical,
    cast(
        cast(
            cast(
                '0x'
                || substr(
                    md5(
                        'breakdown|' || b.source_system || '|' || c.dataset_key || '|' || coalesce(l.canonical, '')
                    ),
                    1,
                    16
                ) as ubigint
            ) as bit
        ) as bigint
    ) as breakdown_sk,
    -- a combination without a pair of a promoted dimension: the source's total over it when its measure is broken
    -- down by that dimension in other combinations of the block, else the dimension does not apply to it (`_Z`)
    case when sx.conformed_key is not null then sx.conformed_key when ts.combo_id is not null then '_T' else '_Z' end
        as sex_key,
    case when sx.match_type is not null then sx.match_type when ts.combo_id is not null then 'absent' else 'none' end
        as sex_match,
    case when ag.conformed_key is not null then ag.conformed_key when ta.combo_id is not null then '_T' else '_Z' end
        as age_key,
    case when ag.match_type is not null then ag.match_type when ta.combo_id is not null then 'absent' else 'none' end
        as age_match,
    c.is_total,
    coalesce(l.bad_pairs, 0) as bad_pairs,
    coalesce(l.repeated_dimensions, 0) as repeated_dimensions,
    coalesce(n.slots, 0) as slots,
    coalesce(
        c.dataset_key <> b.source_system || ':' || b.block_id
        and not starts_with(c.dataset_key, b.source_system || ':' || b.block_id || ':'),
        true
    ) as bad_dataset
from combos as c
cross join block as b
left join pair_lists as l on c.combo_id = l.combo_id
left join slot_counts as n on c.dataset_key = n.dataset_key
left join conformed_keys as sx on c.combo_id = sx.combo_id and sx.promoted_to = 'sex'
left join conformed_keys as ag on c.combo_id = ag.combo_id and ag.promoted_to = 'age'
left join absent_totals as ts on c.combo_id = ts.combo_id and ts.promoted_to = 'sex'
left join absent_totals as ta on c.combo_id = ta.combo_id and ta.promoted_to = 'age'
