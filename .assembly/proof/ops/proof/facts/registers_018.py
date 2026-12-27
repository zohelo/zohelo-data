"""Scenario check of FACTS-018: registers (contractors, monuments, rest areas, study programmes) get their final names.

Written by the architect before the change; ops/proof/renamed.py says how it is proven. The files keep their names. In
each .sql file only the line with `config` changes: `alias` becomes the new name, and `meta` says what the table is:

    meta={"table_type": "source_dimension"}

Everything else of the line, the columns and the rows stay. A comment in these files that names a table by its old name
gets the new one.
"""

from __future__ import annotations

from ops.proof.renamed import Renamed, prove

PROVES = [
    "warehouse/models/gold/nfz_contracts_provider.sql",
    "warehouse/models/gold/nid_monument_register.sql",
    "warehouse/models/gold/gddkia_mop_rest_area.sql",
    "warehouse/models/gold/radon_study_programme.sql",
]
SOURCE_LIST = {"table_type": "source_dimension"}
RENAMED = [
    Renamed(
        "nfz_contracts_provider",
        "dim_nfz_contracts_provider",
        (
            "branch_code, provider_code, voivodeship_key, first_contract_year, last_contract_year, contract_years, "
            "agreements"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "nid_monument_register",
        "dim_nid_monuments_monument",
        (
            "register_key, list_code, voivodeship_key, geography_key, powiat_count, register_number, decision_date, "
            "decision_date_text, objects, numbered_objects, object_names, locality_count, localities, "
            "list_state_date, source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "gddkia_mop_rest_area",
        "dim_gddkia_mop_rest_area",
        (
            "lp, date_key, branch, voivodeship, geography_key, locality, rest_area_name, current_category, "
            "target_category, road_class, road_number, chainage, direction, x, y, manager_kind, manager_name, "
            "source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
    Renamed(
        "radon_study_programme",
        "dim_radon_study_programme",
        (
            "course_uuid, course_code, course_name, level_code, level_name, profile_code, profile_name, isced_code, "
            "isced_name, status_code, status_name, creation_date, liquidation_date, main_institution_uuid, "
            "leading_institution_uuid, leading_institution_name, leading_voivodeship, geography_key, "
            "leading_institution_is_foreign, is_co_led, is_teacher_training, leading_discipline_code, launches, "
            "source_version, raw_sha256"
        ),
        SOURCE_LIST,
    ),
]
# the clean tables the models read: the columns they use, and the values that matter to them
READS = {
    "nfz_contracts_providers": (
        ("branch_code, provider_code, first_contract_year, last_contract_year, contract_years long, agreements long"),
        {},
    ),
    "nid_monuments_decisions": (
        (
            "list_code, woj_code, item_number, register_role, register_number, decision_date date, "
            "decision_date_text, register_key"
        ),
        {},
    ),
    "nid_monuments_items": (
        (
            "list_code, woj_code, item_number, powiat_text, locality_text, object_name, list_state_date date, "
            "register_role"
        ),
        {},
    ),
    "gddkia_mop_rest_areas": (
        (
            "edition_month date, lp int, branch, voivodeship, voivodeship_name, manager_name, manager_kind, "
            "locality, rest_area_name, current_category, target_category, road_class, road_number, chainage, "
            "direction, x, y"
        ),
        {"edition_month": "2026-01-01"},
    ),
    "radon_courses": (
        (
            "course_uuid, course_code, course_name, level_code, level_name, profile_code, profile_name, isced_code, "
            "isced_name, status_code, status_name, creation_date date, liquidation_date date, main_institution_uuid, "
            "leading_institution_uuid, leading_institution_name, leading_voivodeship, "
            "leading_institution_is_foreign flag, is_co_led flag, is_teacher_training flag, leading_discipline_code, "
            "launches int"
        ),
        {},
    ),
}
RESULTS = [
    "dim_nfz_contracts_provider, same rows",
    "dim_nid_monuments_monument, same rows",
    "dim_gddkia_mop_rest_area, same rows",
    "dim_radon_study_programme, same rows",
    "0 readers",
    "listed, 0 deleted",
]

if __name__ == "__main__":
    raise SystemExit(prove("FACTS-018", RENAMED, READS, RESULTS))
