{{ config(
    alias='dim_pig_midas_mining_terrain',
    pre_hook="install spatial; load spatial",
    meta={'table_type': 'source_dimension'}
) }}
{# Gold entity table (register source, playbook section 7; #3533): one row per mining terrain contour (teren
   górniczy) of PIG-PIB MIDAS (register PL-ENV-015) at the newest WFS download (silver.pig_midas_mining_terrains is
   latest-only), current (layer mining_terrains, status 'aktualny') and abolished (layer mining_terrains_archival,
   status 'zniesiony', the producer's archival selection), keyed by layer x contour_id (ID_konturu, the MIDAS contour
   id). Every Silver attribute as published: name, register number, legal dates and decisions with their authorities
   (offices, not persons), legal area in m2 as published and the GIS area, deposit and mineral, the centroid and a
   point on the surface; the geometry stays in Bronze. Areas by the rule of gold.dim_pig_boreholes_borehole (macro
   poc_pig_midas_placement): the point on the surface in the PRG gmina whose boundary covers it; '_Z' outside every
   gmina (at sea) or on a border between two units of that level; codes mapped through poc_map_geography source
   gugik_prg; '_X' when the map does not hold the code. #}
{{ poc_pig_midas_area_entity('pig_midas_mining_terrains') }}
