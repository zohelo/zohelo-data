-- KPI units (decision D33, gold.bridge_kpi_measure): KPI measures whose source unit code has no unit_map.csv row
-- (or whose target unit is not in unit.csv). Their values stay as published, without conversion, and the KPI
-- `unit` is the published unit code.
-- A warning, not a failure: add the unit_map row (with a measure_key_pattern when the code's meaning depends
-- on the measure) once the source's own unit is confirmed.
{{ config(severity='warn') }}

select
    kpi_key,
    measure_key,
    source_system,
    unit_code,
    target_unit_key
from {{ ref('bridge_kpi_measure') }}
where source_unit_key is null or target_base_unit_key is null
