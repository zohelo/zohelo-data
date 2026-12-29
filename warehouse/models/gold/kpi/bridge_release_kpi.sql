{# One row for each KPI that a release brings: by title (seed release_kpi) and, for Eurostat, by dataset code
   (seed kpi_v2_map). The same two rules as silver releases, which keeps its kpi_keys column until its readers
   have changed. Grain: release_id, kpi_key. #}
with releases as (
    select
        release_id,
        publisher,
        title,
        dataset_codes
    from {{ ref('releases') }}
),

by_title as (
    select
        i.release_id,
        r.kpi_key
    from releases as i
    inner join {{ ref('release_kpi') }} as r
        on i.publisher = r.publisher and regexp_matches(lower(i.title), r.pattern)
),

by_dataset as (
    select
        i.release_id,
        m.v2_key as kpi_key
    from releases as i
    cross join unnest(string_split(lower(coalesce(i.dataset_codes, '')), ',')) as c (code)
    inner join {{ ref('kpi_v2_map') }} as m
        on
            m.source_key = 'eurostat'
            and list_contains(string_split(lower(m.dataset), ';'), trim(c.code))
    where i.publisher = 'eurostat'
)

select
    release_id,
    kpi_key
from by_title
union
select
    release_id,
    kpi_key
from by_dataset
