{# Source combination dimension of the dbt sources (Gold redesign P3 PR 3, #3659; docs/model.md "Source-specific
   dimensions on subject facts"): the CTEs that gold.dim_breakdown, dim_breakdown_slot and dim_breakdown_member read,
   the dbt counterpart of warehouse/entity/gold_breakdown_combinations.sql (the per-block sources, P3 PR 4) with the
   same key, slots and conformed keys, computed per dataset of each Gold block (`gold_block`) instead of per per-block
   file. The dataset (dataset_key, poc_breakdown_dataset_key(), macros/source_registration.sql) is
   `<source_system>:<block_id>`, or the finer part of the block a source declares in its registration
   ('breakdown_dataset', starting with `<source_system>:<block_id>:`; un_sdg: the measure, as its one block holds 40
   breakdown dimensions); slots, combinations, keys and the absent rule are per dataset, and source_system and
   block_id are carried along (block_id names the block in dim_dataset and dim_measure, and scopes GUS BDL's map
   rows). Emitted after a model's `with`; the model selects from:
   - `slotted`: one row per pair of a combination (combo_id, gold_block, dataset_key, source_system, block_id,
     dimension_id, code, slot, label: the build stage's newest label of the code in that combination, is_total and
     last_date of the combination).
   - `combinations`: one row per distinct breakdown text of a dataset: gold_block, source_system, block_id,
     dataset_key, combo_id, canonical, breakdown_sk, sex_key, sex_match, age_key, age_match, is_total.
   - `slots`: one row per breakdown dimension of a dataset, in the dataset's own order (first position, then id).
   - `promotion`, `promoted_dimensions`: the rows of gold_stage.map_sex and map_age, and the dataset dimensions
     they promote (a row names the dimension id, or `<block_id>:<dimension id>` for a source whose dimensions are
     label positions without an id, GUS BDL `<subgroup>:n<k>`).
   Rows come from poc_observations(is_incremental()): in an incremental run only the changed blocks.
   Conformed keys (sex, age), as the per-block build: `_Z` when the dataset has no slot of that dimension, or the
   combination has no pair of it and none of its measures is broken down by it in the dataset (a table holding
   several indicators); `_T` for a combination without a pair of it whose measure the dataset breaks down by it in
   other combinations (the source's total over it); else the key of the code's map row when it is `exact` (an exact
   `_T` row is the source's total), `_X` when it is not (no row, another match type, or two slots that disagree).
   `<dim>_match`: exact, broader, narrower, partial, unmapped, conflict; absent (the total without a pair); none (_Z).
   The dbt sources have no qualifier pairs (Eurostat agedef=REACH is per-block only). #}
{% macro poc_breakdown_ctes() %}
    observed as (
        select
            gold_block,
            {{ poc_breakdown_dataset_key() }} as dataset_key,
            source_system,
            block_id,
            measure_key,
            date_key,
            breakdown_json,
            breakdown_label_json,
            is_total
        from ({{ poc_observations(is_incremental()) }})
    ),

    series as (  -- one row per breakdown text and measure of a dataset (the absent rule reads the measures)
        select
            gold_block,
            dataset_key,
            source_system,
            block_id,
            breakdown_json,
            measure_key,
            bool_and(is_total) as is_total,
            max(date_key) as last_date,
            -- the build stage's labels of the codes (null: none) on the newest date, so a renamed code shows its
            -- newest name whatever rows an incremental run reads (the label is a struct field after the date)
            max({'d': date_key, 'l': breakdown_label_json}) filter (where breakdown_label_json is not null)
                as label_state
        from observed
        group by gold_block, dataset_key, source_system, block_id, breakdown_json, measure_key
    ),

    combos as materialized (
        select
            gold_block,
            dataset_key,
            source_system,
            block_id,
            breakdown_json,
            bool_and(is_total) as is_total,
            max(last_date) as last_date,
            {{ poc_breakdown_pairs('breakdown_json') }} as pair_list,
            {{ poc_breakdown_canonical(poc_breakdown_pairs('breakdown_json')) }} as canonical,
            {{ poc_breakdown_pairs("struct_extract(max(label_state), 'l')") }} as label_list,
            row_number() over () as combo_id  -- a small key for the steps below, so the text is joined once
        from series
        group by gold_block, dataset_key, source_system, block_id, breakdown_json
    ),

    pairs as (
        select
            combo_id,
            gold_block,
            dataset_key,
            source_system,
            block_id,
            is_total,
            last_date,
            position,
            pair_list[position].d as dimension_id,
            pair_list[position].c as code,
            label_list
        from (select *, unnest(generate_series(1, len(pair_list))) as position from combos)
    ),

    slots as (  -- the dataset's dimensions in the order they first stand, then by id
        select
            gold_block,
            dataset_key,
            source_system,
            block_id,
            dimension_id,
            row_number() over (
                partition by gold_block, dataset_key order by min(position), dimension_id
            ) as slot,
            count(distinct code) as codes
        from pairs
        group by gold_block, dataset_key, source_system, block_id, dimension_id
    ),

    slotted as (
        select
            p.combo_id,
            p.gold_block,
            p.dataset_key,
            p.source_system,
            p.block_id,
            p.dimension_id,
            p.code,
            s.slot,
            list_filter(p.label_list, lambda l: l.d = p.dimension_id)[1].c as label,
            p.is_total,
            p.last_date
        from pairs as p
        inner join slots as s
            on
                p.gold_block = s.gold_block
                and p.dataset_key = s.dataset_key
                and p.dimension_id = s.dimension_id
    ),

    promotion as (
        select
            'sex' as promoted_to,
            source_system,
            source_dimension,
            source_code as code,
            sex_key as conformed_key,
            match_type
        from {{ ref('map_sex') }}
        union all
        select
            'age' as promoted_to,
            source_system,
            source_dimension,
            source_code as code,
            age_key as conformed_key,
            match_type
        from {{ ref('map_age') }}
    ),

    promoted_dimensions as (  -- the dataset's dimensions that a map promotes
        select distinct
            s.gold_block,
            s.dataset_key,
            s.source_system,
            s.block_id,
            s.dimension_id,
            m.promoted_to,
            m.source_dimension
        from slots as s
        inner join promotion as m
            on
                s.source_system = m.source_system
                and m.source_dimension in (s.dimension_id, s.block_id || ':' || s.dimension_id)
    ),

    promoted as (  -- a pair of a promoted dimension, with its map row if it has one
        select
            p.combo_id,
            d.promoted_to,
            m.conformed_key,
            m.match_type
        from slotted as p
        inner join promoted_dimensions as d
            on
                p.gold_block = d.gold_block
                and p.dataset_key = d.dataset_key
                and p.dimension_id = d.dimension_id
        left join promotion as m
            on
                d.promoted_to = m.promoted_to
                and d.source_system = m.source_system
                and d.source_dimension = m.source_dimension
                and p.code = m.code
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
            combo_id,
            promoted_to,
            case
                when inexact > 0 or len(keys) > 1 then '_X'
                when len(keys) = 0 then '_T'  -- the source's total
                else keys[1]
            end as conformed_key,
            case
                when unmapped > 0 then 'unmapped'
                when inexact > 0 then other_type
                when len(keys) > 1 then 'conflict'
                else 'exact'
            end as match_type
        from conformed
    ),

    series_combos as (  -- the measures of each combination
        select distinct
            c.combo_id,
            c.gold_block,
            c.dataset_key,
            s.measure_key
        from series as s
        inner join combos as c
            on
                s.gold_block = c.gold_block
                and s.dataset_key = c.dataset_key
                and s.breakdown_json = c.breakdown_json
    ),

    absent as (  -- combinations without a pair of a promoted dimension their dataset has
        select
            c.combo_id,
            d.promoted_to
        from combos as c
        inner join (
            select distinct
                gold_block,
                dataset_key,
                promoted_to
            from promoted_dimensions
        ) as d
            on c.gold_block = d.gold_block and c.dataset_key = d.dataset_key
        anti join conformed_keys as f on c.combo_id = f.combo_id and d.promoted_to = f.promoted_to
    ),

    absent_measures as (  -- the measures such a combination stands in
        select distinct
            a.combo_id,
            a.promoted_to,
            m.gold_block,
            m.dataset_key,
            m.measure_key
        from absent as a
        inner join series_combos as m on a.combo_id = m.combo_id
    ),

    measures_with_dimension as (  -- of those measures, the ones that also stand in a combination with a pair of it
        select distinct
            m.gold_block,
            m.dataset_key,
            m.promoted_to,
            m.measure_key
        from (
            select distinct
                gold_block,
                dataset_key,
                promoted_to,
                measure_key
            from absent_measures
        ) as m
        inner join series_combos as s
            on
                m.gold_block = s.gold_block
                and m.dataset_key = s.dataset_key
                and m.measure_key = s.measure_key
        anti join absent as a on s.combo_id = a.combo_id and m.promoted_to = a.promoted_to
    ),

    absent_totals as (  -- the source's total over the dimension: the combination of a measure broken down by it
        select distinct
            a.combo_id,
            a.promoted_to
        from absent_measures as a
        inner join measures_with_dimension as m
            on
                a.gold_block = m.gold_block
                and a.dataset_key = m.dataset_key
                and a.promoted_to = m.promoted_to
                and a.measure_key = m.measure_key
    ),

    combinations as (
        select
            c.gold_block,
            c.source_system,
            c.block_id,
            c.dataset_key,
            c.combo_id,
            c.canonical,
            {{ poc_breakdown_key('c.source_system', 'c.dataset_key', 'c.canonical') }} as breakdown_sk,
            case
                when sx.conformed_key is not null then sx.conformed_key
                when ts.combo_id is not null then '_T'
                else '_Z'
            end as sex_key,
            case
                when sx.match_type is not null then sx.match_type
                when ts.combo_id is not null then 'absent'
                else 'none'
            end as sex_match,
            case
                when ag.conformed_key is not null then ag.conformed_key
                when ta.combo_id is not null then '_T'
                else '_Z'
            end as age_key,
            case
                when ag.match_type is not null then ag.match_type
                when ta.combo_id is not null then 'absent'
                else 'none'
            end as age_match,
            c.is_total
        from combos as c
        left join conformed_keys as sx on c.combo_id = sx.combo_id and sx.promoted_to = 'sex'
        left join conformed_keys as ag on c.combo_id = ag.combo_id and ag.promoted_to = 'age'
        left join absent_totals as ts on c.combo_id = ts.combo_id and ts.promoted_to = 'sex'
        left join absent_totals as ta on c.combo_id = ta.combo_id and ta.promoted_to = 'age'
    )
{% endmacro %}
