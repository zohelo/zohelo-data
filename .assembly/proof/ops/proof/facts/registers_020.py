"""Scenario check of FACTS-020: registers (waters) get their final names.

Written by the architect before the change; ops/proof/renamed.py says how it is proven. The files keep their names. In
each .sql file only the line with `config` changes: `alias` becomes the new name, and `meta` says what the table is:

    meta={"table_type": "source_dimension"}

Everything else of the line, the columns and the rows stay. A comment in these files that names a table by its old name
gets the new one.
"""

from __future__ import annotations

from ops.proof.renamed import Renamed, prove

PROVES = [
    "warehouse/models/gold/wody_polskie_apgw_groundwater_body.sql",
    "warehouse/models/gold/wody_polskie_apgw_surface_water_body.sql",
]
SOURCE_LIST = {"table_type": "source_dimension"}
RENAMED = [
    Renamed(
        "wody_polskie_apgw_groundwater_body",
        "dim_wody_polskie_apgw_groundwater_body",
        (
            "plan_cycle, edition_date, jcwpd_code, jcwpd_number, eu_code, area_km2, river_basin_district_code, "
            "river_basin_districts, river_basin_district_names, water_regions, rzgws, balance_areas, "
            "characteristic_rows, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "wody_polskie_apgw_surface_water_body",
        "dim_wody_polskie_apgw_surface_water_body",
        (
            "plan_cycle, edition_date, jcwp_code, eu_code, jcwp_name, category, is_reservoir, jcwp_type, "
            "designation, change_since_previous_plan, previous_plan_codes, area_km2, length_or_area, "
            "catchment_area_km2, river_basin_district, river_basin_district_code, water_region, rzgw, rdos, "
            "voivodeships, voivodeship_codes, voivodeship_parts, voivodeship_count, voivodeship_key, powiats, "
            "gminas, groundwater_body_codes, monitoring_point_codes_status, monitoring_point_codes_new, "
            "ecological_status, chemical_status, overall_status, risk_assessment, cross_border, "
            "reference_conditions, protected_area_codes, protected_fish_species, has_regulating_structures, "
            "has_measures, continuity_measures, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
]
# the clean tables the models read: the columns they use, and the values that matter to them
READS = {
    "wody_polskie_apgw_groundwater_bodies": (
        (
            "plan_cycle, edition_date date, jcwpd_code, jcwpd_number int, eu_code, area_km2 number, "
            "river_basin_district_code, river_basin_districts, river_basin_district_names, water_regions, rzgws, "
            "balance_areas, characteristic_rows long"
        ),
        {},
    ),
    "wody_polskie_apgw_surface_water_bodies": (
        (
            "plan_cycle, edition_date date, jcwp_code, eu_code, jcwp_name, category, is_reservoir flag, jcwp_type, "
            "designation, change_since_previous_plan, previous_plan_codes, area_km2 number, length_or_area number, "
            "catchment_area_km2 number, river_basin_district, river_basin_district_code, water_region, rzgw, rdos, "
            "voivodeships, voivodeship_codes, voivodeship_parts long, powiats, gminas, groundwater_body_codes, "
            "monitoring_point_codes_status, monitoring_point_codes_new, ecological_status, chemical_status, "
            "overall_status, risk_assessment, cross_border, reference_conditions, protected_area_codes, "
            "protected_fish_species, has_regulating_structures, has_measures, continuity_measures"
        ),
        {"category": "river"},
    ),
}
RESULTS = [
    "dim_wody_polskie_apgw_groundwater_body, same rows",
    "dim_wody_polskie_apgw_surface_water_body, same rows",
    "0 readers",
    "listed, 0 deleted",
]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-020", RENAMED, READS, RESULTS))
