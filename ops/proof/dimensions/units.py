"""Scenario check of DIM-005: gold.dim_unit names the common unit of each unit and the number to multiply by.

Written by the architect before the code. gold.dim_unit (warehouse/models/gold/poc_dim_unit.sql) keeps its rows and
columns and gets three columns at its end:

    common_unit_key  text     base_unit_key of the conformed unit in the list `unit`
    common_factor    double   factor of the conformed unit: value * common_factor is the value in the common unit
    is_listed        boolean  false when the list `unit_map` has no row at all for this source and code

The first two are both empty
- for an index (its base unit begins with "index_"),
- for a unit of a price base (its base unit names a year between underscores, as intl_usd_2011_per_person),
- for "source currency" (its base unit is ncu or begins with ncu_), because the currency differs from row to row,
- for a unit without a conformed unit, and for the special members _Z and _U.
A currency is its own common unit: million PLN belongs to pln, million EUR to eur, and nothing leads from one to the
other. A unit whose rows in `unit_map` depend on the measure has no conformed unit, but it is listed. The special
members are listed.

warehouse/dimension_rules/units.py has after_build(db). It reads gold.dim_unit alone and returns one text when there
are units that are not listed, in the order of their keys, else an empty list:

    2 unknown units: gadgets (ilostat), widgets (ilostat, oecd)
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.observations import observation, put_observations
from ops.proof.product import Product, report, tables
from ops.proof.store import Store

PROVES = ["warehouse/models/gold/poc_dim_unit.sql", "warehouse/dimension_rules/units.py"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
RULE = "warehouse/dimension_rules/units.py"
# The unit of a source and its name there; the lists of the product and the lines below place them.
USED = [
    ("un_wpp", "thousand_persons", "thousand persons"),
    ("nbp_banking", "mln_pln", "PLN million"),
    ("nbp_reserves", "mln_eur", "EUR million"),
    ("sample", "I15", "Index, 2015=100"),
    ("sample", "PPP11", "International dollars of 2011 per person"),
    ("sample", "LCU", "Million, national currency"),
    ("sample", "ha", "Hectares, thousand"),
    ("ilostat", "widgets", "widgets"),
    ("sample", "as named", "as the measure names it"),
]
UNIT = 'index_2015_100,2015=100,"index, 2015 = 100","indeks, 2015 = 100",true,index_2015_100,1,'
MAP = [
    "sample,I15,,index_2015_100",
    "sample,PPP11,,intl_usd_2011_per_person",
    "sample,LCU,,mln_ncu",
    "sample,ha,,thousand_ha",
    "sample,as named,sample:%:people,persons",
]
OLD = [
    "unit_key", "unit_name", "conformed_unit_key", "conformed_unit", "mapped", "sources", "unit_sk", "is_special",
    "is_inferred",
]  # fmt: skip


def common(rows: dict[str, dict[str, Any]], unit: str, value: float) -> str:
    """The value in the common unit of its unit."""
    row = rows[unit]
    if row["common_unit_key"] is None and row["common_factor"] is None:
        return "no common value"
    name = row["common_unit_key"]
    return f"{value * row['common_factor']:.0f} {name.upper() if name in ('pln', 'eur') else name}"


def in_zloty(rows: dict[str, dict[str, Any]]) -> str:
    """A million PLN in its common unit, which a million EUR does not share."""
    apart = rows["mln_pln"]["common_unit_key"] != rows["mln_eur"]["common_unit_key"]
    return common(rows, "mln_pln", 1) + (", never EUR" if apart else ", the same as EUR")


def reported(rows: list[dict[str, Any]]) -> str:
    texts = report(RULE, gold__dim_unit=rows)
    return f"reported: {'; '.join(texts)}" if texts else "nothing reported"


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        product.add("warehouse/seed_rows/unit/_shared.csv", [UNIT])
        product.write(
            "warehouse/seed_rows/unit_map/sample.csv",
            "source_system,unit_code,measure_key_pattern,unit_key\n" + "".join(f"{line}\n" for line in MAP),
        )
        rows = [observation(source, unit_code=code, unit_name=name) for source, code, name in USED]
        waiting = put_observations(store, rows)
        tables(store, "unit", "unit_map", "poc_dim_unit", waiting_blocks=waiting)
        found = {row["unit_key"]: row for row in store.rows("gold.dim_unit")}
        for scenario, words, unit, value, result in [
            ("S-DIM-005-1", "12.5 thousand persons", "thousand_persons", 12.5, "12500 persons"),
            ("S-DIM-005-1", "2 thousand hectares are square metres", "ha", 2, "20000000 m2"),
            ("S-DIM-005-2", "1 mln EUR", "mln_eur", 1, "1000000 EUR"),
            ("S-DIM-005-2", "a million of the currency of the source", "LCU", 1, "no common value"),
            ("S-DIM-005-3", "104.3 of an index with 2015 = 100", "I15", 104.3, "no common value"),
            ("S-DIM-005-3", "dollars in prices of 2011", "PPP11", 5, "no common value"),
            ("S-DIM-005-4", "widgets", "widgets", 3, "no common value"),
            ("S-DIM-005-4", "a unit that depends on the measure", "as named", 3, "no common value"),
            ("S-DIM-005-4", "the special member", "_U", 3, "no common value"),
        ]:
            cases.same(scenario, words, found=lambda u=unit, v=value: common(found, u, v), expected=result)
        cases.same("S-DIM-005-2", "1 mln PLN", found=lambda: in_zloty(found), expected="1000000 PLN, never EUR")
        cases.same(
            "S-DIM-005-1",
            "the columns, and one row per unit",
            found=lambda: (list(found["_U"]), len(found)),
            expected=([*OLD, "common_unit_key", "common_factor", "is_listed"], len(USED) + 2),
        )
        cases.same(
            "S-DIM-005-4",
            "the report after the build",
            found=lambda: reported(list(found.values())),
            expected="reported: 1 unknown unit: widgets (ilostat)",
        )
        two = [{**found["widgets"], "sources": ["ilostat", "oecd"]}, {**found["widgets"], "unit_key": "gadgets"}]
        cases.same(
            "S-DIM-005-4",
            "two unknown units",
            found=lambda: reported(two),
            expected="reported: 2 unknown units: gadgets (ilostat), widgets (ilostat, oecd)",
        )
        cases.same(
            "S-DIM-005-4",
            "no unknown unit",
            found=lambda: reported([row for name, row in found.items() if name != "widgets"]),
            expected="nothing reported",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
