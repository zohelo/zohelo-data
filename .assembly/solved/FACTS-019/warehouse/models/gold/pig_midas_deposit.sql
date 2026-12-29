{{ config(
    alias='dim_pig_midas_deposit',
    pre_hook="install spatial; load spatial",
    meta={'table_type': 'source_dimension'}
) }}
{# Gold entity table (register source, playbook section 7; #3533): one row per mineral deposit contour of PIG-PIB MIDAS
   (register PL-ENV-015) at the newest WFS download (silver.pig_midas_deposits is latest-only), documented deposits
   (layer deposits) and deposits removed from the balance (layer deposits_removed, the producer's archival selection),
   keyed by layer x objectid, the grain the WFS publishes: a deposit (deposit_number, "Numer złoża", the register's
   identifier of the deposit) has one contour per field and mineral, so its number repeats; no contour is merged or
   picked. Every Silver attribute as published: deposit name and field, mineral code and mineral (Polish and English),
   all minerals of the deposit, document, boundary update, removal note, remarks, location method, coordinate system,
   mining office, GIS area, the centroid and a point on the surface; the geometry stays in Bronze. Areas by the rule of
   gold.dim_pig_boreholes_borehole (macro poc_pig_midas_placement): the point on the surface in the PRG gmina whose boundary covers
   it; '_Z' outside every gmina (at sea) or on a border between two units of that level; codes mapped through
   poc_map_geography source gugik_prg; '_X' when the map does not hold the code. #}
{{ poc_pig_midas_placement('pig_midas_deposits', "layer || ':' || objectid") }}

select
    c.layer,
    c.objectid,
    c.deposit_number,
    c.deposit_name,
    c.deposit_field,
    c.mineral_code,
    c.mineral,
    c.mineral_en,
    c.minerals_all,
    c.document_number,
    c.boundary_update,
    c.removal_note,
    c.remarks,
    c.within_other_deposit,
    c.location_method,
    c.location_annex,
    c.coordinate_system,
    c.mining_office,
    c.shape_area_m2,
    c.centroid_lon,
    c.centroid_lat,
    c.point_lon,
    c.point_lat,
    {{ poc_pig_midas_area_columns() }},
    c.snapshot_date,
    c.source_version,
    c.raw_sha256
from contours as c
{{ poc_pig_midas_area_joins() }}
