{{ config(alias='dim_wody_polskie_apgw_planning_unit', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; #3535): one row per planning unit of the Wody Polskie aPGW
   database (register PL-ENV-013): river basin districts (RBD_MS_CD), water regions (RB_MS_CD) and the areas of the
   regional water management boards (RZGW_MS_CD), keyed by plan_cycle x unit_kind x unit_code, from
   silver.wody_polskie_apgw_planning_units (newest copy of each plan cycle's geodatabase). Every Silver attribute as
   published: EU code, Polish and English name, parent district, the districts and water regions an RZGW covers as
   published lists, competent authorities (offices) and the published area (km²; a district's area includes the part
   outside Poland that the plan covers). These units are hydrographic, not administrative: no TERYT key. #}
select
    plan_cycle,
    edition_date,
    unit_kind,
    unit_code,
    eu_code,
    name_pl,
    name_en,
    river_basin_district_code,
    river_basin_district_codes,
    water_region_codes,
    competent_authority,
    other_authorities,
    area_km2,
    source_version,
    raw_sha256
from {{ ref('wody_polskie_apgw_planning_units') }}
