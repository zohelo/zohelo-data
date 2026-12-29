"""Scenario check of DIM-030: gold.bridge_nuts_version says which Polish region of one NUTS version became which.

Written by the architect before the code. The model bridge_nuts_version.sql reads the list `nuts_pl` alone and has one
row per link from a region of one version to a region of the next:

    from_version, from_code   '2021' or '2024', and the code
    to_version, to_code       the next version, '2024' or '2027', and the code there
    match_kind                'same area' or 'part of' (the area of to_code is a part of from_code)
    from_key, to_key          the geography_key of both rows of the list

- The regions of 2021 and of 2024 are the rows with the relation "current"; the two versions are the same for Poland.
- The regions of 2027 are the same rows without those that were replaced, and the rows with the relation "from_2027". A
  current row is replaced when its geography_key is among the related_keys (separated by spaces) of a row "from_2027"
  of the same nuts_level.
- A region that stays has one row "same area" with its own code. A replaced one has a row "part of" for each of the new
  regions that name it.

The description file has table_type bridge and rows_at_most, and not_null on the first five columns.

warehouse/dimension_rules/nuts_version.py has after_build(db). It reads gold.dim_series and gold.bridge_nuts_version,
changes nothing (the values stay with the area _X) and returns one text per code, in their order, for the Polish regions
that no version knows: geography_source_code of three to five characters (capital letters and digits) that begins with
PL, with geography_key _X, neither a from_code nor a to_code, and not PLR, the southern polar regions:

    not matched, reported: PLX99 of eurostat, 2 series
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.geography import nuts_2027, put_parents
from ops.proof.product import Product, report, tables
from ops.proof.store import Store

PROVES = [
    "warehouse/models/gold/dimensions/bridge_nuts_version.sql",
    "warehouse/models/gold/dimensions/_bridge_nuts_version.yml",
    "warehouse/dimension_rules/nuts_version.py",
]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
TABLE = "gold.bridge_nuts_version"
SPLIT = "BDL:040410600000"


def loaded(rows: list[dict[str, Any]], codes: list[tuple[str, str, str]]) -> str:
    names = ("source_system", "geography_source_code", "geography_key")
    series = [dict(zip(names, code, strict=True)) for code in codes]
    before = [dict(row) for row in series]
    texts = report(PROVES[2], gold__dim_series=series, gold__bridge_nuts_version=rows)
    return "; ".join(texts) + ("" if series == before else ", the series have changed") if texts else "nothing reported"


def main() -> int:
    cases = Cases()
    with Store() as store, Product():
        put_parents(
            store,
            [
                nuts_2027("PL61A", "Bydgoski", SPLIT),
                nuts_2027("PL61B", "Toruński", SPLIT),
                nuts_2027("PL62A", "Two old ones together", "BDL:042815600000 BDL:042815500000"),
            ],
        )
        rows: list[dict[str, Any]] = []

        def built() -> str:
            tables(store, "bridge_nuts_version")
            rows.extend(store.rows(TABLE))
            return "built" if rows else "no rows"

        cases.same("S-DIM-030-3", "the table is built", found=built, expected="built")
        unknown = [("eurostat", "PLX99", "_X")] * 2
        others = [("eurostat", "PL21", "TERC:12"), ("eurostat", "PL61A", "_X"), ("eurostat", "DEX99", "_X")]
        more = [("sample", "PLN", "PL"), ("sample", "Poland, all", "_X"), ("sample", "PLR", "_X")]
        cases.same(
            "S-DIM-030-3",
            "PLX99",
            found=lambda: loaded(rows, [*unknown, *others, *more]),
            expected="not matched, reported: PLX99 of eurostat, 2 series",
        )
        cases.same(
            "S-DIM-030-3", "only known codes", found=lambda: loaded(rows, others + more), expected="nothing reported"
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
