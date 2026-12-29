{{ config(
    alias='dim_pig_boreholes_borehole',
    pre_hook="install spatial; load spatial",
    meta={'table_type': 'source_dimension'}
) }}
{# Gold entity table (register source, playbook section 7; #3529): one row per borehole of the PIG-PIB Central
   Geological Database (CBDG), subsystem boreholes (register PL-ENV-014), keyed by the register's own identifier
   id_cbdg, at the newest WFS download (silver.pig_boreholes_boreholes is latest-only). Attributes as the WFS publishes
   them (Polish, with its English labels): depth, stratigraphy, drilling purpose and year, elevation, coordinates, the
   location basis, the locality, archive, inventory number, core store, geophysics, analyses and studies. Borehole names
   stay out of Gold, as in the build stage gold.build_pig_boreholes; the WFS's gmina, powiat and voivodeship names are
   not used to place a borehole (build stage cross-check, Dev trial 45899934080).
   Areas by the build stage's rule: the borehole's point (EPSG:4326) in the PRG gmina (silver.prg_units) whose boundary
   covers it; the powiat and voivodeship are the first four and two digits of that gmina's TERYT code. A level gets a
   code only when every gmina covering the point agrees on it (a point on a border between two units of that level
   gets none at that level); a level without a code, and every level of a point outside every gmina (at sea, across
   the border), is '_Z'. Codes are mapped through poc_map_geography source gugik_prg (PRG unit codes are TERC keys,
   'TERC:<code>' of dim_geography); a code the map does not hold stays '_X', with the code kept. #}
with geo as (
    select
        source_code,
        geography_key
    from {{ ref('poc_map_geography') }}
    where source_system = 'gugik_prg'
),

gminas as materialized (
    select
        teryt_code,
        st_geomfromwkb(geometry_wkb) as geom
    from {{ ref('prg_units') }}
    where unit_level = 'gmina'
),

boreholes as materialized (
    select * from {{ ref('pig_boreholes_boreholes') }}
),

hits as (
    select
        b.id_cbdg,
        g.teryt_code
    from boreholes as b
    inner join gminas as g on st_intersects(g.geom, st_point(b.point_lon, b.point_lat))
),

placed as (  -- one row per borehole that falls in at least one gmina; a code only when all its gminas agree
    select
        id_cbdg,
        case when count(distinct teryt_code) = 1 then min(teryt_code) end as gmina_teryt_code,
        case when count(distinct substr(teryt_code, 1, 4)) = 1 then min(substr(teryt_code, 1, 4)) end as powiat_code,
        case when count(distinct substr(teryt_code, 1, 2)) = 1 then min(substr(teryt_code, 1, 2)) end as woj_code
    from hits
    group by id_cbdg
)

select
    b.id_cbdg,
    b.objectid,
    b.depth_m,
    b.stratigraphy,
    b.stratigraphy_en,
    b.drilling_purpose,
    b.drilling_purpose_en,
    b.drilling_year,
    b.elevation_m_asl,
    b.longitude_dms,
    b.latitude_dms,
    b.x_pl1992,
    b.y_pl1992,
    b.point_lon,
    b.point_lat,
    b.location_basis,
    b.location_basis_en,
    b.locality,
    p.gmina_teryt_code,
    case when p.gmina_teryt_code is null then '_Z' else coalesce(gm.geography_key, '_X') end as gmina_key,
    case when p.powiat_code is null then '_Z' else coalesce(pw.geography_key, '_X') end as powiat_key,
    case when p.woj_code is null then '_Z' else coalesce(wo.geography_key, '_X') end as voivodeship_key,
    b.archive,
    b.inventory_number,
    b.core_store,
    b.geophysics,
    b.analyses,
    b.studies,
    b.studies_en,
    b.snapshot_date,
    b.source_version,
    b.raw_sha256
from boreholes as b
left join placed as p on b.id_cbdg = p.id_cbdg
left join geo as gm on p.gmina_teryt_code = gm.source_code
left join geo as pw on p.powiat_code = pw.source_code
left join geo as wo on p.woj_code = wo.source_code
