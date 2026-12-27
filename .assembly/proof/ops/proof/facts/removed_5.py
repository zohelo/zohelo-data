"""Scenario check of FACTS-031: the descriptions of the two older tables of areas are gone.

Written by the architect before the change. DIM-017 removed the models geo_unit and geo_unit_wikidata and made their
facts columns of the shared list of areas (model poc_dim_geography). This issue changes the two description files:

    _wikidata.yml  describes nothing any more: `version: 2` and `models: []` stay
    _gold.yml      the entry geo_unit goes; the entry poc_dim_geography describes the moved columns, each with a
                   sentence that says what it is, its unit and where it comes from:
                     from PRG       area_km2 (area in km2), area_includes_sea (true for the country only, whose area
                                    holds internal and territorial sea waters), centroid_lon, centroid_lat (the middle
                                    point in degrees, computed in EPSG:2180)
                     from Wikidata  wikidata_qid (not unique: a city with powiat rights is one item for two codes),
                                    website, wikipedia_pl, wikipedia_en

The other entries and tests of _gold.yml stay as they are. A column `geo_unit` of the UNESCO tables is another thing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.removed import Project, named

ROOT = Path(__file__).resolve().parents[3]
PROVES = ["warehouse/models/gold/_wikidata.yml", "warehouse/models/gold/_gold.yml"]
OLD = ["geo_unit", "geo_unit_wikidata"]
SHARED = "poc_dim_geography"
# what the description of each moved column has to say
MOVED = {
    "area_km2": "km2",
    "area_includes_sea": "sea",
    "centroid_lon": "degrees",
    "centroid_lat": "degrees",
    "wikidata_qid": "Wikidata",
    "website": "Wikidata",
    "wikipedia_pl": "Wikipedia",
    "wikipedia_en": "Wikipedia",
}
STAYS = {SHARED: 5, "geo_neighbour": 6, "poc_map_geography": 4, "poc_dim_unit": 4, "poc_build_check": 1}


def described() -> dict[str, Any]:
    """The columns that the shared list of areas describes, with their texts."""
    models = yaml.safe_load((ROOT / PROVES[1]).read_text(encoding="utf-8"))["models"]
    columns = next(model["columns"] for model in models if model["name"] == SHARED)
    return {column["name"]: " ".join(str(column.get("description", "")).split()) for column in columns}


def says(column: str, word: str) -> str:
    """Whether the column has a description with the word it needs."""
    text = described().get(column, "")
    return "described" if word.lower() in text.lower() and len(text) > len(word) + 10 else f"not described: {text!r}"


def missing(project: Project) -> list[str]:
    """What dbt says about the two tables when it reads the project."""
    if not project.nodes:
        return [project.printed[-300:]]
    return [line for line in project.printed.splitlines() if "geo_unit" in line]


def main() -> int:
    """The two scenarios of FACTS-031."""
    cases, project = Cases(), Project()
    one, two = "S-FACTS-031-1", "S-FACTS-031-2"
    cases.same(
        one, "what reads or describes the two tables", found=lambda: f"{len(named(OLD))} matches", expected="0 matches"
    )
    cases.same(one, "what dbt says about them", found=lambda: missing(project), expected=[])
    cases.same(one, "what the files say of other models", found=lambda: project.lost(STAYS), expected=[])
    for column, word in MOVED.items():
        cases.same(two, column, found=lambda column=column, word=word: says(column, word), expected="described")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
