-- Gold redesign P2 (#3633 item 8): a KPI aggregated by sum has no non_additive measure. A sum KPI is one with a
-- kpi_v2_map row of aggregation sum, or one of warehouse/semantic.py SUMS (population, gdp_current_prices, the Gold
-- v1 sums without a kpi_v2_map row); its measures are its gold.bridge_kpi_measure rows. A row returned: a measure
-- the semantic layer sums although gold.dim_indicator calls it non_additive. Declare its additivity in
-- warehouse/seed_rows/indicator_additivity/<source_system>.csv, or correct the KPI's aggregation.
with sum_kpis as (
    select distinct concept_key as kpi_key
    from {{ ref('kpi_v2_map') }}
    where aggregation = 'sum' and coalesce(concept_key, '') != ''
    union
    select kpi_key
    from (values ('population'), ('gdp_current_prices')) as s (kpi_key)
)

select
    b.kpi_key,
    i.measure_key,
    i.unit_key,
    i.conformed_unit_key,
    i.additivity,
    i.additivity_basis
from {{ ref('bridge_kpi_measure') }} as b
inner join sum_kpis as s on b.kpi_key = s.kpi_key
inner join {{ ref('poc_dim_indicator') }} as i on b.measure_key = i.measure_key
where i.additivity = 'non_additive'
