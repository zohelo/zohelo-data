{{ config(alias='measure_dimensions', schema=var('meta_schema', 'meta')) }}
{# Gold PoC: which dimensions each activated measure offers (scenarios 2 and 3): geography
   levels, time (frequency and range) and every breakdown with its members. Derived from
   dim_series here; in v1 from the sources' structure definitions. A series' breakdown pairs come from its
   combination (gold.dim_breakdown by breakdown_sk, the dimension of each slot from gold.dim_breakdown_slot; Gold
   redesign P3 PR 3, #3659): the same members as the breakdown text gave; sex members are dim_series.sex_key. Time
   members are the measure's frequencies in gold.dim_measure (every frequency its observations stand in), for the
   measures with series: dim_series keeps one frequency per series (the smallest), so a measure whose series stand
   in two frequency facts would otherwise lose one (#3649). #}
with series as (
    select
        s.*,
        g.level_name
    from {{ ref('poc_dim_series') }} as s
    left join {{ ref('poc_dim_geography') }} as g on s.geography_key = g.geography_key
),

geography as (
    select
        measure_key,
        'geography' as dimension,
        list(distinct level_name order by level_name) as members,
        count(distinct geography_key) as member_count,
        bool_or(geography_key = '_X') as has_unmatched
    from series
    group by measure_key
),

time_dim as (
    select
        m.measure_key,
        'time' as dimension,
        m.frequencies as members,
        len(m.frequencies) as member_count,
        false as has_unmatched
    from {{ ref('poc_dim_measure') }} as m
    where m.measure_key in (select s.measure_key from series as s)
),

pairs as (  -- the (dimension, code) pairs of each combination: its slot codes, named by gold.dim_breakdown_slot
    select
        b.breakdown_sk,
        s.dimension_id as key,
        [
            b.slot_1_code, b.slot_2_code, b.slot_3_code, b.slot_4_code,
            b.slot_5_code, b.slot_6_code, b.slot_7_code, b.slot_8_code
        ][s.slot] as code
    from {{ ref('poc_dim_breakdown') }} as b
    inner join {{ ref('poc_dim_breakdown_slot') }} as s
        on b.dataset_key = s.dataset_key and b.gold_block = s.gold_block
),

breakdowns as (
    select
        keyed.measure_key,
        coalesce(a.dimension_key, keyed.key) as dimension,
        case
            when coalesce(a.dimension_key, keyed.key) = 'sex'
                then list(distinct keyed.sex_key order by keyed.sex_key)
            else list(distinct keyed.code order by keyed.code)
        end as members,
        case
            when coalesce(a.dimension_key, keyed.key) = 'sex' then count(distinct keyed.sex_key)
            else count(distinct keyed.code)
        end as member_count,
        false as has_unmatched
    from (
        select
            s.measure_key,
            s.source_system,
            s.sex_key,
            p.key,
            p.code
        from series as s
        inner join pairs as p on s.breakdown_sk = p.breakdown_sk
        where p.code is not null
    ) as keyed
    left join {{ ref('dimension_alias') }} as a
        on keyed.source_system = a.source_system and keyed.key = a.source_dimension
    group by keyed.measure_key, coalesce(a.dimension_key, keyed.key)
)

select
    measure_key,
    dimension,
    members,
    member_count,
    has_unmatched
from (
    select * from geography
    union all
    select * from time_dim
    union all
    select * from breakdowns
) as united
