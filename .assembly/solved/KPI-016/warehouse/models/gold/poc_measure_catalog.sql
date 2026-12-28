{{ config(alias='measure_catalog', schema=var('meta_schema', 'meta')) }}
{# The measure catalogue with its bilingual names (O47): every row and column of gold.dim_measure (listed, so a new
   dim_measure column is added here on purpose; kpi_keys, the semantic layer's KPI filter, is left out) plus name_pl, name_en and
   name_unclear from gold.measure_name (null where a measure has no reviewed name yet). A leaf on purpose: no model
   reads it, so a names pull request rebuilds this table only. Joining the names into poc_dim_measure itself would
   make gold.measure_name an input of every scoped metrics model (poc_metrics reads poc_dim_measure), and each new
   names batch would rebuild all of them (warehouse/changed.py). zohelo-bi's catalogue reads this table. #}
select
    d.measure_key,
    d.dataset_key,
    d.source_system,
    d.block_id,
    d.block_name,
    d.measure_name,
    d.measure_codes,
    d.unit_key,
    d.frequencies,
    d.first_date,
    d.last_date,
    d.series,
    d.points,
    d.areas,
    d.activated,
    d.status,
    d.silver_rows,
    n.name_pl,
    n.name_en,
    n.unclear as name_unclear
from {{ ref('poc_dim_measure') }} as d
left join {{ ref('measure_name') }} as n on d.measure_key = n.measure_key
