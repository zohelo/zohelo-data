{# Report of the codes that no shared list knows (DIM-008): per source of poc_dim_source without the special
   ones, and per kind age, area and sex. A report, not a dimension. #}
{{ config(alias='unmatched_code', schema='meta', materialized='table') }}
with sources as (
    select source_system
    from {{ ref('poc_dim_source') }}
    where not is_special
),

kinds as (
    select unnest(['age', 'area', 'sex']) as kind
),

found as (  -- the distinct codes per source and kind that no shared list matches
    select distinct
        source_system,
        promoted_to as kind,
        code
    from {{ ref('poc_dim_breakdown_member') }}
    where is_matched = false and promoted_to in ('age', 'sex')
    union all
    select distinct
        source_system,
        'area' as kind,
        source_code as code
    from {{ ref('poc_map_geography') }}
    where not matched
),

counts as (
    select
        source_system,
        kind,
        count(*) as not_matched
    from found
    group by source_system, kind
),

listed as (
    select
        source_system,
        kind,
        string_agg(code, ', ' order by code) as codes
    from (
        select
            source_system,
            kind,
            code,
            row_number() over (partition by source_system, kind order by code) as place
        from found
    ) as ranked
    where place <= 20
    group by source_system, kind
)

select
    cast(s.source_system as varchar) as source_system,
    cast(k.kind as varchar) as kind,
    cast(coalesce(c.not_matched, 0) as bigint) as not_matched,
    cast(l.codes as varchar) as codes
from sources as s
cross join kinds as k
left join counts as c
    on s.source_system = c.source_system and k.kind = c.kind
left join listed as l
    on s.source_system = l.source_system and k.kind = l.kind
