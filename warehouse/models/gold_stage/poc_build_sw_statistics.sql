{{ config(alias='build_sw_statistics', tags=['gold_block']) }}
{# Gold build stage: Prison Service monthly statistics (register PLG-032), observations of
   silver.sw_statistics_monthly, Poland, monthly (date_key = first day of the report month; every value is a stock on
   the month's last day, which belongs to the measure definition). Block 'monthly'. measure_key =
   sw_statistics:<table>:<unit>:<measure> (frequency M only, so one frequency per measure_key). Breakdowns: the
   prison-service district of table 2 ({"district": <name as published>}; districts are not voivodeships, so the area
   stays Poland) and women of table 1 ({"sex": "F"}, sex_code F); the row Ogółem and both sexes are the total. Values
   and units as published (D33): persons, places, pct (occupancy rate in per cent). Cells without a value (a dash) are
   not loaded. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'sw_statistics'
)

select
    'sw_statistics' as source_system,
    'monthly' as block_id,
    'Prison Service monthly statistics (persons held, districts, capacity)' as block_name,
    'sw_statistics:' || s.table_code || ':' || s.unit_code || ':' || s.measure_code as measure_key,
    case (s.table_code || ':' || s.measure_code)
        when 't1_population:total' then 'Persons held in prisons and remand centres, end of month'
        when 't1_population:pretrial' then 'Pre-trial detainees held, end of month'
        when 't1_population:convicted' then 'Convicted persons held, end of month'
        when 't1_population:punished' then 'Persons held for petty offences (ukarani), end of month'
        when 't2_districts:total' then 'Persons held by prison-service district, end of month'
        when 't2_districts:pretrial' then 'Pre-trial detainees held by prison-service district, end of month'
        when 't2_districts:convicted' then 'Convicted persons held by prison-service district, end of month'
        when 't2_districts:punished' then 'Persons held for petty offences by prison-service district, end of month'
        when 't4_capacity:capacity_registered' then 'Prison capacity, registered (places), end of month'
        when 't4_capacity:capacity_out_of_use' then 'Prison places out of use (excluded from capacity), end of month'
        when 't4_capacity:capacity_actual' then 'Prison capacity, actual (places), end of month'
        when 't4_capacity:capacity_residential' then 'Prison capacity of residential wards (places), end of month'
        when 't4_capacity:capacity_other_wards' then 'Prison capacity of other wards (places), end of month'
        when 't4_capacity:held_registered' then 'Persons held, registered, end of month'
        when 't4_capacity:held_held_outside' then 'Persons held outside the prison units, end of month'
        when 't4_capacity:held_actual' then 'Persons held, actually present, end of month'
        when 't4_capacity:held_residential' then 'Persons held in residential wards, end of month'
        when 't4_capacity:held_other_wards' then 'Persons held in other wards, end of month'
        when 't4_capacity:occupancy_residential' then 'Prison occupancy rate of residential wards (%), end of month'
        when 't4_capacity:occupancy_other_wards' then 'Prison occupancy rate of other wards (%), end of month'
    end as measure_name,
    s.measure_code as measure_codes,
    s.unit_code,
    case s.unit_code when 'persons' then 'persons' when 'places' then 'places' when 'pct' then 'per cent' end
        as unit_name,
    'PL' as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'M' as frequency,
    s.period_month as date_key,
    s.entity as period_label,
    case
        when s.breakdown_code <> 'total' then '{"district":"' || s.breakdown_code || '"}'
        when s.sex_code = 'F' then '{"sex":"F"}'
        else '{}'
    end as breakdown_json,
    case
        when s.breakdown_code <> 'total' then '{"district":"' || s.breakdown_code || '"}'
        when s.sex_code = 'F' then '{"sex":"women"}'
    end as breakdown_label_json,
    s.sex_code,
    s.breakdown_code = 'total' and s.sex_code = 'T' as is_total,
    s.value,
    'ok' as observation_status_key,
    s.source_version,
    s.raw_sha256
from {{ ref('sw_statistics_monthly') }} as s
left join geo as g on g.source_code = 'PL'
where s.cell_status = 'ok'
