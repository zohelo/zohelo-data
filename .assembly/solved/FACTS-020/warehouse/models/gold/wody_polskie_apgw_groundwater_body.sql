{{ config(alias='dim_wody_polskie_apgw_groundwater_body', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; #3535): one row per groundwater body (JCWPd) of the Wody
   Polskie aPGW database (register PL-ENV-013), keyed by plan_cycle x jcwpd_code (the plan's official JCWPd code), from
   silver.wody_polskie_apgw_groundwater_bodies (newest copy of each plan cycle's geodatabase). Every Silver attribute
   as published: number, EU code, published area (km²), the river basin district code (from the code, guarded in
   Silver) and the published names of its districts, water regions, RZGW and water balance areas. The database
   publishes no voivodeship, powiat or gmina for a JCWPd, so this table has no territory key (a geometry intersection
   with PRG is not done; the geometry stays in Landing). #}
select
    plan_cycle,
    edition_date,
    jcwpd_code,
    jcwpd_number,
    eu_code,
    area_km2,
    river_basin_district_code,
    river_basin_districts,
    river_basin_district_names,
    water_regions,
    rzgws,
    balance_areas,
    characteristic_rows,
    source_version,
    raw_sha256
from {{ ref('wody_polskie_apgw_groundwater_bodies') }}
