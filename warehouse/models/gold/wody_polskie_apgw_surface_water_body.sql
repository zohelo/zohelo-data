{{ config(alias='dim_wody_polskie_apgw_surface_water_body', meta={'table_type': 'source_dimension'}) }}
{# Gold entity table (register source, playbook section 7; #3535): one row per surface water body (JCWP) of the Wody
   Polskie spatial database of the update of the river basin management plans (aPGW, register PL-ENV-013), keyed by
   plan_cycle x jcwp_code (the plan's official JCWP code; silver.wody_polskie_apgw_surface_water_bodies keeps the
   newest copy of each plan cycle's geodatabase). Every Silver attribute as published: name, category and reservoir
   flag, type, designation, change since the previous plan, published area and length, river basin district, water
   region, RZGW, RDOŚ, the published voivodeship, powiat and gmina lists, groundwater bodies, monitoring points, status
   and risk assessments ('-909' / '-907' kept as the publisher's markers), protected areas and measures flags. The
   plan holds no data on persons.
   voivodeship_key: the TERC key of dim_geography of the one voivodeship the published list names (its TERYT code in
   brackets, Silver voivodeship_codes), mapped through poc_map_geography source wody_polskie_apgw; a body whose list
   names two or more voivodeships, or none, is '_Z' (voivodeship_count tells the two apart); a code the map does not
   hold is '_X'. Powiats and gminas stay as the published lists (no single-unit key). #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'wody_polskie_apgw'
),

bodies as (
    select
        *,
        case
            when coalesce(voivodeship_codes, '') = '' then 0
            else len(string_split(voivodeship_codes, ','))
        end as voivodeship_count
    from {{ ref('wody_polskie_apgw_surface_water_bodies') }}
)

select
    b.plan_cycle,
    b.edition_date,
    b.jcwp_code,
    b.eu_code,
    b.jcwp_name,
    b.category,
    b.is_reservoir,
    b.jcwp_type,
    b.designation,
    b.change_since_previous_plan,
    b.previous_plan_codes,
    b.area_km2,
    b.length_or_area,
    b.catchment_area_km2,
    b.river_basin_district,
    b.river_basin_district_code,
    b.water_region,
    b.rzgw,
    b.rdos,
    b.voivodeships,
    b.voivodeship_codes,
    b.voivodeship_parts,
    b.voivodeship_count,
    case
        when b.voivodeship_count <> 1 then '_Z'
        else coalesce(g.geography_key, '_X')
    end as voivodeship_key,
    b.powiats,
    b.gminas,
    b.groundwater_body_codes,
    b.monitoring_point_codes_status,
    b.monitoring_point_codes_new,
    b.ecological_status,
    b.chemical_status,
    b.overall_status,
    b.risk_assessment,
    b.cross_border,
    b.reference_conditions,
    b.protected_area_codes,
    b.protected_fish_species,
    b.has_regulating_structures,
    b.has_measures,
    b.continuity_measures,
    b.source_version,
    b.raw_sha256
from bodies as b
left join geo as g on b.voivodeship_count = 1 and b.voivodeship_codes = g.source_code
