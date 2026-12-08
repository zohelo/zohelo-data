-- gold.publish joins the facts to poc_dim_measure and gold.bridge_kpi_measure on measure_key (warehouse/kpi.py), and
-- gold.coverage enters poc_dim_measure as activated = false rows. The export is right only while no coverage row can
-- reach a KPI row. Fails on
-- (a) a measure_key that has a coverage row and an activated row in poc_dim_measure (the joins would pick up the
--     coverage row: a block whose coverage block_id differs from the build's block_id), or
-- (b) a bridge measure without an activated row in poc_dim_measure.
-- A kpi_measure pattern that matches a coverage key is not checked: the bridge keeps activated measures only, and a
-- KPI whose measure is not activated yet matches its coverage key on purpose. Fix the data or the model.
select
    'coverage row shares an activated measure_key' as problem,
    measure_key
from {{ ref('poc_dim_measure') }}
group by measure_key
having bool_or(activated) and bool_or(not activated)
union all
select
    'bridge measure is not an activated measure' as problem,
    b.measure_key
from {{ ref('bridge_kpi_measure') }} as b
where not exists (
    select 1
    from {{ ref('poc_dim_measure') }} as m
    where m.measure_key = b.measure_key and m.activated
)
