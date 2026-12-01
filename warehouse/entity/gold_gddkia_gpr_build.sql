-- Gold build stage of GDDKiA's traffic census GPR (register PL-ENV-022), by rule (docs/gold-coverage.md; rule in
-- docs/sources/gddkia_gpr.md "Gold by rule"): every published value of silver.gddkia_gpr_sdrr, the average annual
-- daily traffic (SDRR) of each measured section and vehicle class and each section's length, national roads (dk)
-- and voivodeship roads (dw), every edition Bronze keeps, in the common observation shape (the 21 columns of
-- poc_build_nbp.sql, same order). Applied by warehouse/observations.py to the table's files as one block. Relations:
--   silver      the data files of silver.gddkia_gpr_sdrr (one cell: edition x road class x section x vehicle class,
--               with the section's road number, name, length and voivodeship repeated on each of its cells)
--   geo_map     gold.map_geography rows of gddkia_gpr (the static TERYT voivodeship rows and PL of
--               macros/sources/gddkia_gpr.sql, never Silver)
--   block_id    = gddkia_gpr_sdrr (the Silver table)
--   measure_key = gddkia_gpr:gddkia_gpr_sdrr:veh_per_day:<road class>.<vehicle class>@A for the SDRR (vehicles per
--                 day; vehicle class motor_vehicles = the SDRR of all motor vehicles, then the classes as the edition
--                 prints them: 2020/21 counts cars and minibuses together, cars_minibuses, 2025 apart, cars and
--                 minibuses) and gddkia_gpr:gddkia_gpr_sdrr:km:<road class>.length_km@A for the section's length;
--                 every key has one frequency (A)
--   geography   = the voivodeship the file states for the section ("Nr woj.", the TERYT code), through the source's
--                 static rows of the map; a code without a Gold area stays _X with its code
--   breakdown   = {"road": <road number>, "section": <section number, 5 digits>}, the road number and the section
--                 name as label. A section is not a total; a sum over sections (the curated network means) is never
--                 computed here
--   value       = as published (D33: vehicles per day, km; never rescaled); a published 0 is a 0
--   date_key    = 1 January of the edition year (2020 for GPR 2020/21, 2025), frequency A, period_label the edition
--                 as published (2020/21, 2025)
--   status      = ok (a counted value as printed; the 2020/21 national-roads erratum replaces its sections in Silver,
--                 a later publication of GDDKiA's own figures)
-- Not loaded: '-' (no measurement on the section: value_status not_measured, no value in Silver; never 0). The
-- length is the section's own attribute, repeated by Silver on each vehicle-class cell, and is taken once per
-- section from its motor_vehicles cell (the cell every section has once, Silver's unique grain), never by row
-- position. The curated poc_build_gddkia_gpr (block sdrr, its own keys) stays the KPI layer.
with traffic as (
    select
        s.*,
        'veh_per_day' as unit_code,
        s.vehicle_class as measure_code,
        s.value as cell_value
    from silver as s
    where s.value_status = 'ok' and s.value is not null
),

lengths as (
    select
        s.*,
        'km' as unit_code,
        'length_km' as measure_code,
        s.length_km as cell_value
    from silver as s
    where s.vehicle_class = 'motor_vehicles' and s.length_km is not null
),

cells as (
    select * from traffic
    union all
    select * from lengths
)

select
    'gddkia_gpr' as source_system,
    'gddkia_gpr_sdrr' as block_id,
    'GDDKiA traffic census GPR: average annual daily traffic (SDRR) and length of each measured road section'
        as block_name,
    'gddkia_gpr:gddkia_gpr_sdrr:' || c.unit_code || ':' || c.road_class || '.' || c.measure_code || '@A'
        as measure_key,
    case c.road_class when 'dk' then 'National roads' else 'Voivodeship roads' end
    || ', ' || case c.measure_code
        when 'length_km' then 'length of the measured section'
        when 'motor_vehicles' then 'SDRR, motor vehicles'
        when 'motorcycles' then 'SDRR, motorcycles'
        when 'cars' then 'SDRR, passenger cars'
        when 'cars_minibuses' then 'SDRR, passenger cars and minibuses'
        when 'minibuses' then 'SDRR, minibuses'
        when 'light_goods_vehicles' then 'SDRR, light goods vehicles'
        when 'trucks_without_trailer' then 'SDRR, trucks without trailer'
        when 'trucks_with_trailer' then 'SDRR, trucks with trailer'
        when 'buses' then 'SDRR, buses'
        when 'agricultural_tractors' then 'SDRR, agricultural tractors'
    end || ' (GDDKiA GPR)' as measure_name,
    c.road_class || '.' || c.measure_code as measure_codes,
    c.unit_code,
    case c.unit_code when 'veh_per_day' then 'vehicles per day' else 'kilometres' end as unit_name,
    c.voivodeship_code as geography_source_code,
    coalesce(g.geography_key, '_X') as geography_key,
    'A' as frequency,
    make_date(c.edition_year, 1, 1) as date_key,
    c.edition_label as period_label,
    cast(json_object('road', c.road_number, 'section', c.section_code) as varchar) as breakdown_json,
    cast(json_object('road', c.road_number, 'section', c.section_name) as varchar) as breakdown_label_json,
    cast(null as varchar) as sex_code,
    false as is_total,
    cast(c.cell_value as double) as value,
    'ok' as observation_status_key,
    c.source_version,
    c.raw_sha256
from cells as c
left join geo_map as g on c.voivodeship_code = g.source_code
