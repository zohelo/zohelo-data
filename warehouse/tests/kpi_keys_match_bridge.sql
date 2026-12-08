-- Gold redesign P1 (#3609): dim_measure.kpi_keys and gold.bridge_kpi_measure must name the same KPI × measure
-- pairs. The semantic layer filters KPIs by kpi_keys and the export joins the bridge; a difference means a KPI
-- metric and the published file would read different measures.
with from_dim as (
    select
        d.measure_key,
        k.kpi_key
    from {{ ref('poc_dim_measure') }} as d,
        unnest(string_split(trim(d.kpi_keys, '|'), '|')) as k (kpi_key)
    where d.kpi_keys is not null
),

from_bridge as (
    select
        measure_key,
        kpi_key
    from {{ ref('bridge_kpi_measure') }}
)

select
    coalesce(d.measure_key, b.measure_key) as measure_key,
    coalesce(d.kpi_key, b.kpi_key) as kpi_key,
    case when b.kpi_key is null then 'only in dim_measure.kpi_keys' else 'only in bridge_kpi_measure' end as side
from from_dim as d
full outer join from_bridge as b on d.measure_key = b.measure_key and d.kpi_key = b.kpi_key
where d.kpi_key is null or b.kpi_key is null
