"""Scenario check of DIM-018: four lists that belong to one source each have the name of a list of that source.

Written by the architect before the code. Only the name of the table changes (`alias` in the config of the model); the
names of the files, the columns and the rows stay. New names in gold:

    teryt_locality.sql                    dim_gus_teryt_locality
    prng_object.sql                       dim_gugik_prng_object
    poc_dim_protected_area.sql            dim_gdos_crfop_protected_area
    wody_polskie_apgw_planning_unit.sql   dim_wody_polskie_apgw_planning_unit

A reader of an old name is a program file (.sql or .py under warehouse, ingestion and ops) that reads gold.<old name>,
or a model that still makes it. The texts and settings of a source that name its tables are no readers.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from hashlib import sha256
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.geography import put_parents
from ops.proof.product import tables
from ops.proof.store import ROOT, Store

GOLD = "warehouse/models/gold"
PROVES = [
    f"{GOLD}/teryt_locality.sql",
    f"{GOLD}/prng_object.sql",
    f"{GOLD}/poc_dim_protected_area.sql",
    f"{GOLD}/wody_polskie_apgw_planning_unit.sql",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
# model: words of the case, old name, new name, digest of its two rows before the change
LISTS = {
    "teryt_locality": ("teryt_locality", "teryt_locality", "dim_gus_teryt_locality", "854692b4d7fe68d3"),
    "prng_object": ("prng_object", "prng_object", "dim_gugik_prng_object", "f9287ebba3c790fa"),
    "poc_dim_protected_area": (
        "protected area",
        "dim_protected_area",
        "dim_gdos_crfop_protected_area",
        "856107ab51da966d",
    ),
    "wody_polskie_apgw_planning_unit": (
        "planning unit",
        "wody_polskie_apgw_planning_unit",
        "dim_wody_polskie_apgw_planning_unit",
        "60536718a8bd9a23",
    ),
}
WATER = """plan_cycle edition_date unit_kind unit_code eu_code name_pl name_en river_basin_district_code
    river_basin_district_codes water_region_codes competent_authority other_authorities area_km2 source_version
    raw_sha256"""
NATURE = """inspire_id fop_id natura2000_site_code form_group form_type name archiwalny_flag created_date area_ha
    supervisor natura2000_directive protection_plan conservation_tasks buffer_zone buffer_area_ha reserve_kind
    protection_type ecosystem_type documentation_site_kind ecological_site_kind legal_acts last_act_published_date
    source_version raw_sha256"""
OBJECTS = """prng_id entity iip_id name name_specific name_generic name_genitive name_adjective name_status
    object_category object_kind parent_locality_name parent_locality_prng_id additional_info external_system external_id
    simc_id source_document_title source_document_date source_document_publisher historical_name variant_name
    additional_name additional_name_language additional_name_latin endonym endonym_language endonym_latin exonym
    exonym_language exonym_latin representation_kind coordinates_wgs84 coordinates_pl1992_xy latitude longitude
    voivodeship_names powiat_names gmina_names gmina_codes gmina_count version_start_at version_at valid_from
    export_date source_version raw_sha256"""


def two(columns: str, **fields: Any) -> list[dict[str, Any]]:
    """Two rows of a clean table: each column holds its name and the number of the row."""
    return [{**{name: f"{name} {number}" for name in columns.split()}, **fields} for number in (1, 2)]


def fill(store: Store) -> None:
    """The clean tables behind the four lists."""
    put_parents(store)
    areas = [("1465011", "TERC:1465011"), ("1465", "TERC:1465"), ("14", "TERC:14")]
    store.put(
        "gold_stage.map_geography",
        [
            {"source_system": source, "source_code": code, "geography_key": key, "matched": True}
            for source in ("gus_teryt", "gugik_prng")
            for code, key in areas
        ],
    )
    names = "simc_code name_pl locality_type_code parent_simc_code source_version raw_sha256"
    places = two(names, has_common_name=False, state_date=date(2026, 1, 1), catalogue_date=date(2026, 1, 1))
    codes = ("1465011", "9999999")
    store.put("silver.teryt_simc", [{**row, "gmina_terc_code": code} for row, code in zip(places, codes, strict=True)])
    store.put("silver.prng_objects", two(OBJECTS))
    member = {"gmina_code": "1465011", "powiat_code": "1465", "voivodeship_code": "14"}
    store.put("silver.prng_object_gminas", [{"prng_id": "prng_id 1", **member}])
    store.put("silver.gdos_crfop_protected_areas", two(NATURE))
    store.put("silver.wody_polskie_apgw_planning_units", two(WATER))


def digest(rows: Iterable[dict[str, Any]]) -> str:
    return sha256("\n".join(sorted(str(row) for row in rows)).encode()).hexdigest()[:16]


def built(store: Store, model: str) -> str:
    """The new name when the table has it and its two rows are those of before."""
    _, old, new, before = LISTS[model]
    tables(store, model)
    if not store.exists(f"gold.{new}"):
        return old if store.exists(f"gold.{old}") else "no table"
    found = digest(store.rows(f"gold.{new}"))
    return new + ("" if found == before else f" with other rows, {found}")


def readers() -> str:
    """The program files that read or make a table with an old name."""
    found = []
    files = [path for part in ("warehouse", "ingestion", "ops") for path in sorted((ROOT / part).rglob("*.*"))]
    for path in files:
        name = path.relative_to(ROOT).as_posix()
        if path.suffix not in (".sql", ".py") or name.startswith(("ops/proof/", "warehouse/target/")):
            continue
        text = re.sub(r"\{#.*?#\}", "", path.read_text(encoding="utf-8"), flags=re.S)
        for _, old, _, _ in LISTS.values():
            if re.search(rf"\bgold\.{old}\b|alias\s*=\s*['\"]{old}['\"]", text):
                found.append(f"{name} ({old})")
    return f"{len(found)} readers" + (f": {', '.join(found)}" if found else "")


def main() -> int:
    cases = Cases()
    with Store() as store:
        fill(store)
        for model, (words, _, new, _) in LISTS.items():
            cases.same("S-DIM-018-1", words, found=lambda m=model: built(store, m), expected=new)
    cases.same("S-DIM-018-2", "old names", found=readers, expected="0 readers")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
