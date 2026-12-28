"""Scenario check of DIM-001: an area is found by its official code, a name only helps where a source has no code.

Written by the architect before the code. The list warehouse/dimension_rules/area_names.csv is finished
(name,geography_key: the 16 voivodeships as "woj. śląskie" and "województwo śląskie").

gold_stage.map_geography (warehouse/models/gold_stage/poc_map_geography.sql) keeps its columns and rows and changes in
two things:
- Units of BDL. The unit id of BDL (silver.bdl_units, 12 characters) holds the TERYT code: characters 3-4 are the
  voivodeship, 8-9 the county, 10-11 the commune and 12 its type. For the levels 2, 5 and 6 of source gus_bdl the area
  is therefore 'TERC:' and that code (2, 4 or 7 characters), whatever the name says. Only when gold.dim_geography has no
  such area the row of today stays.
- Names of the checked list. Every source without codes gets each name of area_names.csv as a further source_code with
  its area. A source has no codes when the map has a voivodeship of it whose source_code is the name of the area, in any
  case of letters. A row that the source has already stays as it is. The model reads the list as the models of
  warehouse/models/gold/seed_rows/ read theirs.

gold.dim_geography needs no change for this; poc_dim_geography.sql is named in the issue for later ones.

warehouse/dimension_rules/area_match.py has after_build(db). It reads gold.dim_geography, gold.dim_series and
silver.bdl_units, changes nothing and returns, each group in the order of source and code:

    not matched, 2 possible areas listed: census "Jasienica": TERC:1434152, TERC:2402052
    not matched, 0 possible areas listed: census "Atlantis"
        one for each source_system and geography_source_code of gold.dim_series with the area _X; possible areas are the
        ones with that name (name_pl or name_en) in any case of letters, by their key
    gus_bdl 071400000000 is TERC:14, listed as different: its name "ŚLĄSKIE" is TERC:24
        one for each unit of BDL of level 2 whose name, in any case of letters, is the name of another voivodeship
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.geography import put_borders, put_parents, square
from ops.proof.product import report, tables
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold_stage/poc_map_geography.sql",
    "warehouse/dimension_rules/area_names.csv",
    "warehouse/dimension_rules/area_match.py",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
RULE = "warehouse/dimension_rules/area_match.py"
UNITS = [
    ("071400000000", "ŚLĄSKIE", 2),  # the wrong name beside the code of Mazowieckie
    ("012400000000", "ŚLĄSKIE", 2),
    ("071412865000", "Powiat m. st. Warszawa", 5),
    ("071412865011", "Warszawa, miasto stołeczne", 6),
    ("071412434152", "Jasienica (gmina wiejska)", 6),
    ("030210106999", "Commune that is gone", 6),
    ("030210199011", "Bolesławiec (gmina miejska)", 6),
]
WAITING = [
    "unctad_fdi_flows_stock", "unctad_merchandise_trade", "unctad_services_trade", "who_observations",
    "unesco_uis_observations", "faostat_observations",
]  # fmt: skip
COUNTRY = [{"unit_id": "000000000000", "name": "POLSKA", "level": 0}]


class Areas:
    """The two tables of one build, read once."""

    def __init__(self, store: Store) -> None:
        self.names = {row["geography_key"]: row for row in store.rows("gold.dim_geography")}
        self.map = {
            (row["source_system"], row["source_code"]): row["geography_key"]
            for row in store.rows("gold_stage.map_geography")
        }
        self.units = store.rows("silver.bdl_units")

    def area(self, source: str, code: str) -> str:
        key = self.map.get((source, code), "not in the map")
        return f"{key} {self.names[key]['name']}" if key.startswith("TERC:") and len(key) == 12 else key

    def says(self, series: list[tuple[str, str, str]], units: list[dict[str, Any]] | None = None) -> str:
        names = ("source_system", "geography_key", "geography_source_code")
        rows = [dict(zip(names, one, strict=True)) for one in series]
        found = {"gold__dim_geography": list(self.names.values()), "gold__dim_series": rows}
        return "; ".join(report(RULE, **found, silver__bdl_units=self.units if units is None else units)) or "nothing"


def main() -> int:
    cases = Cases()
    with Store() as store:
        put_parents(store, units=UNITS)
        put_borders(store, [("kraj", "0", "Polska", 31270500.0, square(19, 52))])
        tables(store, "poc_dim_geography", "dbw_area", "poc_map_geography", waiting_models=WAITING)
        areas = Areas(store)
    for scenario, words, source, code, result in [
        ("S-DIM-001-1", "TERYT 1465011 in the unit id of BDL", "gus_bdl", "071412865011", "TERC:1465011 Warszawa"),
        ("S-DIM-001-1", "a county", "gus_bdl", "071412865000", "TERC:1465"),
        ("S-DIM-001-1", "the seven digits of the export", "gus_bdl", "1465011", "TERC:1465011 Warszawa"),
        ("S-DIM-001-1", "a code without an area", "gus_bdl", "030210106999", "_X"),
        ("S-DIM-001-1", "an old code, the row of today stays", "gus_bdl", "030210199011", "TERC:0201011 Bolesławiec"),
        ("S-DIM-001-2", "Jasienica with a code", "gus_bdl", "071412434152", "TERC:1434152 Jasienica"),
        ("S-DIM-001-3", '"woj. śląskie"', "gus_culture", "woj. śląskie", "TERC:24"),
        ("S-DIM-001-3", "the other form of the name", "ms_krs", "województwo mazowieckie", "TERC:14"),
        ("S-DIM-001-3", "the name of before", "gus_culture", "śląskie", "TERC:24"),
        ("S-DIM-001-3", "a source with codes gets no names", "rspo", "woj. śląskie", "not in the map"),
        ("S-DIM-001-4", "code 14, name Śląskie", "gus_bdl", "071400000000", "TERC:14"),
    ]:
        cases.same(scenario, words, found=lambda s=source, c=code: areas.area(s, c), expected=result)
    known = ("nbp", "PL", "PL")
    cases.same(
        "S-DIM-001-2",
        '"Jasienica" without a county',
        found=lambda: areas.says([known, *[("census", "_X", "Jasienica")] * 2, ("census", "_X", "Atlantis")], COUNTRY),
        expected='not matched, 0 possible areas listed: census "Atlantis"; '
        'not matched, 2 possible areas listed: census "Jasienica": TERC:1434152, TERC:2402052',
    )
    cases.same(
        "S-DIM-001-4",
        "the difference is listed",
        found=lambda: areas.says([known]),
        expected='gus_bdl 071400000000 is TERC:14, listed as different: its name "ŚLĄSKIE" is TERC:24',
    )
    cases.same(
        "S-DIM-001-4",
        "names in other letters are no difference",
        found=lambda: areas.says([known], [{"unit_id": "012400000000", "name": "Śląskie", "level": 2}]),
        expected="nothing",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
