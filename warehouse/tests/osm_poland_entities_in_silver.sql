-- osm_poland: every voivodeship x extract date in Bronze (every landed release) yields Silver rows, and every extract
-- date in Silver holds all 16 voivodeships; returns what is missing. A Silver filter that drops a copy, or a release
-- landed in part, would otherwise thin the counts silently.
with bronze as (
    select distinct
        entity,
        source_version
    from {{ source('osm_poland', 'osm_poland_tag_counts') }}
),

silver as (
    select
        entity,
        source_version,
        count(*) as row_count
    from {{ ref('osm_poland_tag_counts') }}
    group by entity, source_version
)

select
    b.entity,
    b.source_version,
    'no Silver rows' as problem
from bronze as b
left join silver as s on b.entity = s.entity and b.source_version = s.source_version
where s.row_count is null
union all
select
    'all' as entity,
    cast(extract_date as varchar) as source_version,
    count(distinct voivodeship) || ' voivodeships' as problem
from {{ ref('osm_poland_tag_counts') }}
group by extract_date
having count(distinct voivodeship) <> 16
union all
select
    'all' as entity,
    '' as source_version,
    'no rows' as problem
from (select count(*) as n from {{ ref('osm_poland_tag_counts') }}) as t
where t.n = 0
