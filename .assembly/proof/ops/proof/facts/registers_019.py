"""Scenario check of FACTS-019: registers (boreholes and mining) get their final names.

Written by the architect before the change; ops/proof/renamed.py says how it is proven. The files keep their names. In
each .sql file only the line with `config` changes: `alias` becomes the new name, and `meta` says what the table is:

    meta={"table_type": "source_dimension"}

Everything else of the line, the columns and the rows stay. A comment in these files that names a table by its old name
gets the new one.
"""

from __future__ import annotations

from ops.proof.renamed import Renamed, prove

PROVES = [
    "warehouse/models/gold/pig_borehole.sql",
    "warehouse/models/gold/pig_midas_deposit.sql",
    "warehouse/models/gold/pig_midas_mining_area.sql",
    "warehouse/models/gold/pig_midas_mining_terrain.sql",
]
SOURCE_LIST = {"table_type": "source_dimension"}
RENAMED = [
    Renamed(
        "pig_borehole",
        "dim_pig_boreholes_borehole",
        (
            "id_cbdg, objectid, depth_m, stratigraphy, stratigraphy_en, drilling_purpose, drilling_purpose_en, "
            "drilling_year, elevation_m_asl, longitude_dms, latitude_dms, x_pl1992, y_pl1992, point_lon, point_lat, "
            "location_basis, location_basis_en, locality, gmina_teryt_code, gmina_key, powiat_key, voivodeship_key, "
            "archive, inventory_number, core_store, geophysics, analyses, studies, studies_en, snapshot_date, "
            "source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "pig_midas_deposit",
        "dim_pig_midas_deposit",
        (
            "layer, objectid, deposit_number, deposit_name, deposit_field, mineral_code, mineral, mineral_en, "
            "minerals_all, document_number, boundary_update, removal_note, remarks, within_other_deposit, "
            "location_method, location_annex, coordinate_system, mining_office, shape_area_m2, centroid_lon, "
            "centroid_lat, point_lon, point_lat, gmina_teryt_code, gmina_key, powiat_key, voivodeship_key, "
            "snapshot_date, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "pig_midas_mining_area",
        "dim_pig_midas_mining_area",
        (
            "layer, contour_id, objectid, name, status, register_number, established_on, valid_until, "
            "designating_decision, designating_authority, legal_area_m2, mining_office, comment, "
            "abolishing_decision, abolishing_authority, abolished_on, deposit_number, deposit_name, mineral, "
            "coordinate_system, map_sheet, shape_area_m2, centroid_lon, centroid_lat, point_lon, point_lat, "
            "gmina_teryt_code, gmina_key, powiat_key, voivodeship_key, snapshot_date, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "pig_midas_mining_terrain",
        "dim_pig_midas_mining_terrain",
        (
            "layer, contour_id, objectid, name, status, register_number, established_on, valid_until, "
            "designating_decision, designating_authority, legal_area_m2, mining_office, comment, "
            "abolishing_decision, abolishing_authority, abolished_on, deposit_number, deposit_name, mineral, "
            "coordinate_system, map_sheet, shape_area_m2, centroid_lon, centroid_lat, point_lon, point_lat, "
            "gmina_teryt_code, gmina_key, powiat_key, voivodeship_key, snapshot_date, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
]
# the clean tables the models read: the columns they use, and the values that matter to them
READS = {
    "pig_boreholes_boreholes": (
        (
            "id_cbdg long, objectid long, depth_m number, stratigraphy, stratigraphy_en, drilling_purpose, "
            "drilling_purpose_en, drilling_year long, elevation_m_asl number, longitude_dms, latitude_dms, "
            "x_pl1992 number, y_pl1992 number, location_basis, location_basis_en, locality, archive, "
            "inventory_number, core_store, geophysics, analyses, studies, studies_en, point_lon number, "
            "point_lat number, snapshot_date date"
        ),
        {},
    ),
    "prg_units": (
        "layer, unit_level, teryt_code, geometry_wkb bytes",
        {},
    ),
    "pig_midas_deposits": (
        (
            "layer, objectid long, deposit_number long, deposit_name, deposit_field, mineral_code, mineral, "
            "mineral_en, minerals_all, document_number, boundary_update, removal_note, remarks, "
            "within_other_deposit, location_method, location_annex, coordinate_system, mining_office, "
            "shape_area_m2 number, centroid_lon number, centroid_lat number, point_lon number, point_lat number, "
            "snapshot_date date"
        ),
        {"layer": "deposits"},
    ),
    "pig_midas_mining_areas": (
        (
            "layer, contour_id long, objectid long, name, status, register_number, established_on date, "
            "valid_until date, designating_decision, designating_authority, legal_area_m2 number, mining_office, "
            "comment, abolishing_decision, abolishing_authority, abolished_on date, deposit_number long, "
            "deposit_name, mineral, coordinate_system, map_sheet, shape_area_m2 number, centroid_lon number, "
            "centroid_lat number, point_lon number, point_lat number, snapshot_date date"
        ),
        {},
    ),
    "pig_midas_mining_terrains": (
        (
            "layer, contour_id long, objectid long, name, status, register_number, established_on date, "
            "valid_until date, designating_decision, designating_authority, legal_area_m2 number, mining_office, "
            "comment, abolishing_decision, abolishing_authority, abolished_on date, deposit_number long, "
            "deposit_name, mineral, coordinate_system, map_sheet, shape_area_m2 number, centroid_lon number, "
            "centroid_lat number, point_lon number, point_lat number, snapshot_date date"
        ),
        {},
    ),
}
RESULTS = [
    "dim_pig_boreholes_borehole, same rows",
    "dim_pig_midas_deposit, same rows",
    "dim_pig_midas_mining_area, same rows",
    "dim_pig_midas_mining_terrain, same rows",
    "0 readers",
    "listed, 0 deleted",
]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-019", RENAMED, READS, RESULTS))
