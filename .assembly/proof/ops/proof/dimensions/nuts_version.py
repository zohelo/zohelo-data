"""Scenario check of DIM-003: gold.bridge_nuts_version says which Polish region of one NUTS version became which.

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

import yaml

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
COLUMNS = ["from_version", "from_code", "to_version", "to_code", "match_kind", "from_key", "to_key"]
SPLIT = "BDL:040410600000"


def links(rows: list[dict[str, Any]], version: str, code: str) -> str:
    """The links that leave a region, as the number of rows of each kind."""
    found = [row for row in rows if (row["from_version"], row["from_code"]) == (version, code)]
    kinds = sorted({row["match_kind"] for row in found})
    codes = " ".join(sorted(row["to_code"] for row in found))
    return f"{len(found)} rows " + ", ".join(f'"{kind}"' for kind in kinds) + f": {codes}"


def kind(rows: list[dict[str, Any]], version: str, code: str) -> str:
    found = [row for row in rows if (row["from_version"], row["from_code"], row["to_code"]) == (version, code, code)]
    return " and ".join(row["match_kind"] for row in found) or "no row"


def counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    steps = [f"{row['from_version']} to {row['to_version']}, {row['match_kind']}" for row in rows]
    return {step: steps.count(step) for step in sorted(set(steps))}


def described(product: Product) -> str:
    models = yaml.safe_load(product.read(PROVES[1]))["models"]
    model = next(model for model in models if model["name"] == "bridge_nuts_version")
    meta, texts = model["config"]["meta"], {column["name"]: column for column in model["columns"]}
    lacks = [name for name in COLUMNS if not texts.get(name, {}).get("description")]
    lacks += [
        name for name in COLUMNS[:5] if "not_null" not in (texts[name].get("tests") or texts[name].get("data_tests"))
    ]
    lacks += [] if meta["table_type"] == "bridge" and 195 <= meta["rows_at_most"] <= 10_000 else ["meta"]
    return f"lacks {', '.join(lacks)}" if lacks or not model.get("description") else "complete"


def loaded(rows: list[dict[str, Any]], codes: list[tuple[str, str, str]]) -> str:
    names = ("source_system", "geography_source_code", "geography_key")
    series = [dict(zip(names, code, strict=True)) for code in codes]
    before = [dict(row) for row in series]
    texts = report(PROVES[2], gold__dim_series=series, gold__bridge_nuts_version=rows)
    return "; ".join(texts) + ("" if series == before else ", the series have changed") if texts else "nothing reported"


def main() -> int:
    cases = Cases()
    with Store() as store, Product() as product:
        put_parents(
            store,
            [
                nuts_2027("PL61A", "Bydgoski", SPLIT),
                nuts_2027("PL61B", "Toruński", SPLIT),
                nuts_2027("PL62A", "Two old ones together", "BDL:042815600000 BDL:042815500000"),
            ],
        )
        codes = {row["geography_key"]: row["nuts_code"] for row in store.rows("gold.nuts_pl")}
        rows: list[dict[str, Any]] = []

        def built() -> list[dict[str, Any]]:
            tables(store, "bridge_nuts_version")
            rows.extend(store.rows(TABLE))
            return rows

        cases.same(
            "S-DIM-003-1", "code of 2024 and of 2027", found=lambda: kind(built(), "2024", "PL21"), expected="same area"
        )
        cases.same(
            "S-DIM-003-1", "code of 2021 and of 2024", found=lambda: kind(rows, "2021", "PL613"), expected="same area"
        )
        two = sorted(codes[key] for key in ("BDL:042815600000", "BDL:042815500000"))
        cases.same(
            "S-DIM-003-1",
            "all regions",
            found=lambda: counts(rows),
            expected={"2021 to 2024, same area": 97, "2024 to 2027, part of": 4, "2024 to 2027, same area": 94},
        )
        cases.same("S-DIM-003-1", "the columns", found=lambda: list(rows[0]), expected=COLUMNS)
        cases.same("S-DIM-003-1", "the description file", found=lambda: described(product), expected="complete")
        cases.same(
            "S-DIM-003-2",
            "1 region, 2 new ones",
            found=lambda: links(rows, "2024", "PL613"),
            expected='2 rows "part of": PL61A PL61B',
        )
        for code in two:
            cases.same(
                "S-DIM-003-2",
                f"a new region of two old ones, {code}",
                found=lambda c=code: links(rows, "2024", c),
                expected='1 rows "part of": PL62A',
            )
        cases.same(
            "S-DIM-003-2",
            "the keys of both sides",
            found=lambda: [(row["from_key"], row["to_key"]) for row in rows if row["to_code"] == "PL61B"],
            expected=[(SPLIT, "NUTS:PL61B")],
        )
        unknown = [("eurostat", "PLX99", "_X")] * 2
        others = [("eurostat", "PL21", "TERC:12"), ("eurostat", "PL61A", "_X"), ("eurostat", "DEX99", "_X")]
        more = [("sample", "PLN", "PL"), ("sample", "Poland, all", "_X"), ("sample", "PLR", "_X")]
        cases.same(
            "S-DIM-003-3",
            "PLX99",
            found=lambda: loaded(rows, [*unknown, *others, *more]),
            expected="not matched, reported: PLX99 of eurostat, 2 series",
        )
        cases.same(
            "S-DIM-003-3", "only known codes", found=lambda: loaded(rows, others + more), expected="nothing reported"
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
