{# Report of the codes that no shared list knows, per source and kind (DIM-034): one row per source of
   poc_dim_source without the special ones, and per kind age, area and sex, also when nothing is counted.
   not_matched counts the different codes; codes lists the first 20 of them in the order of the alphabet. #}
{{
    config(
        alias='unmatched_code',
        schema='meta',
        materialized='table',
    )
}}

with sources as (
    select s.source_system
    from {{ ref('poc_dim_source') }} as s
    where not s.is_special
),

kinds as (
    select unnest(['age', 'area', 'sex']) as kind
),

not_matched as (  -- one row per code of a kind that no shared list matches
    select distinct
        m.source_system,
        m.promoted_to as kind,
        m.code
    from {{ ref('poc_dim_breakdown_member') }} as m
    where m.is_matched = false and m.promoted_to in ('age', 'sex')
    union all
    select distinct
        g.source_system,
        'area' as kind,
        g.source_code as code
    from {{ ref('poc_map_geography') }} as g
    where g.matched = false
),

ranked as (
    select
        n.source_system,
        n.kind,
        n.code,
        row_number() over (partition by n.source_system, n.kind order by n.code) as place
    from not_matched as n
)

select
    s.source_system,
    k.kind,
    count(r.code) as not_matched,
    string_agg(r.code, ', ' order by r.code) filter (where r.place <= 20) as codes
from sources as s
cross join kinds as k
left join ranked as r
    on
        s.source_system = r.source_system
        and k.kind = r.kind
group by s.source_system, k.kind
order by s.source_system, k.kind
