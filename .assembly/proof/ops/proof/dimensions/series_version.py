"""Scenario check of DIM-004: a series about a region says which NUTS versions know its region.

Written by the architect before the code. gold.dim_series (warehouse/models/gold/poc_dim_series.sql) keeps its rows and
columns and gets the last column nuts_version (text), taken from gold.bridge_nuts_version by the code that the source
wrote (the column geography_source_code of gold.dim_series):

- A version knows a code when the bridge has it as from_code with that from_version, or as to_code with that to_version.
- 2027 is only named when no older version knows the code, or when last_date of the series is 2027-01-01 or later: a
  series that ends before 2027 was made with the older versions.
- The text is "NUTS 2024", "NUTS 2021 and 2024" or "NUTS 2021, 2024 and 2027".
- Empty for a code that no version knows, so for countries and all other areas.

gold.bridge_nuts_version is made by the model bridge_nuts_version (DIM-003) with the columns from_version, from_code,
to_version, to_code, match_kind, from_key, to_key; the versions are text. Its codes stand there several times.

No full build and no step for the stored table is needed: the plan of a build sees that the code of this one model
changed and makes its table anew from the stored build stages (full_refresh_models in warehouse/changed.py). So the
settings of the model stay as they are. The check begins with a table of before that has rows and lacks the column.

warehouse/dimension_rules/series_version.py has after_build(db). It reads gold.dim_series alone and returns one text per
source, in their order, for series without a version whose geography_source_code is a Polish region: three to five
characters (capital letters and digits) that begin with PL, but not PLR, the southern polar regions:

    without a NUTS version: 3 series of eurostat (PL11, PLX9)
"""

from __future__ import annotations

from datetime import date
from typing import Any

from ops.proof.cases import Cases
from ops.proof.observations import HOLDER, observation, put_observations
from ops.proof.product import report, tables
from ops.proof.store import Store

PROVES = ["warehouse/models/gold/poc_dim_series.sql", "warehouse/dimension_rules/series_version.py"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
# from version, code, to version, code, kind
LINKS = [
    ("2021", "PL21", "2024", "PL21", "same area"),
    ("2024", "PL21", "2027", "PL21", "same area"),
    ("2021", "PL613", "2024", "PL613", "same area"),
    ("2024", "PL613", "2027", "PL61A", "part of"),
    ("2024", "PL613", "2027", "PL61B", "part of"),
    ("2021", "PL9X", "2024", "PL24A", "part of"),
    ("2024", "PL24A", "2027", "PL27A", "part of"),
]
# code of the source, area, last year
SERIES = [
    ("PL21", "TERC:12", 2025),
    ("PL613", "BDL:040410600000", 2025),
    ("PL24A", "NUTS:PL24A", 2025),
    ("PL61A", "NUTS:PL61A", 2027),
    ("PL9X", "NUTS:PL9X", 2025),
    ("PL", "PL", 2027),
    ("DE", "DE", 2025),
    ("PL11", "NUTS:PL11", 2010),
    ("PLR", "_X", 2025),
]
OLD = [
    "series_key", "measure_key", "geography_key", "source_system", "block_id", "frequency", "unit_key", "breakdown_sk",
    "sex_key", "is_total", "first_date", "last_date", "points", "geography_source_code", "gold_block",
]  # fmt: skip


def of_before() -> dict[str, Any]:
    """A row of the stored table before this issue."""
    texts = {name: "before" for name in OLD}
    other = {"breakdown_sk": 1, "is_total": True, "points": 2, "gold_block": HOLDER}
    return {**texts, **other, "first_date": date(2024, 1, 1), "last_date": date(2025, 1, 1)}


def rows_of(code: str, area: str, year: int, measure: str = "value") -> list[dict[str, Any]]:
    """Two yearly values of a series."""
    return [
        observation(
            "eurostat", measure=measure, geography_source_code=code, geography_key=area, date_key=date(day, 1, 1)
        )
        for day in (year - 1, year)
    ]


def said(rows: list[dict[str, Any]]) -> str:
    return "; ".join(report(PROVES[1], gold__dim_series=rows)) or "nothing reported"


def main() -> int:
    cases = Cases()
    with Store() as store:
        names = ("from_version", "from_code", "to_version", "to_code", "match_kind")
        links = [{**dict(zip(names, link, strict=True)), "from_key": "", "to_key": ""} for link in LINKS]
        store.put("gold.bridge_nuts_version", links)
        rows = [row for one in SERIES for row in rows_of(*one)]
        waiting = put_observations(store, [*rows, *rows_of("PL21", "TERC:12", 2027, "later")])
        store.put("gold.dim_series", [of_before()])
        planned = {"waiting_blocks": waiting, "full_refresh_models": ["poc_dim_series"], "changed_blocks": []}
        tables(store, "poc_dim_series", **planned)
        found = {(row["geography_source_code"], row["last_date"].year): row for row in store.rows("gold.dim_series")}

        def version(code: str, year: int) -> str:
            text = found[code, year]["nuts_version"]
            return "empty" if text is None else f'"{text}"'

        for scenario, words, code, year, result in [
            ("S-DIM-004-1", "codes of 2024", "PL24A", 2025, '"NUTS 2024"'),
            ("S-DIM-004-1", "codes of 2027", "PL61A", 2027, '"NUTS 2027"'),
            ("S-DIM-004-1", "codes of 2021", "PL9X", 2025, '"NUTS 2021"'),
            ("S-DIM-004-2", "unchanged codes", "PL21", 2025, '"NUTS 2021 and 2024"'),
            ("S-DIM-004-2", "a region that is split in 2027", "PL613", 2025, '"NUTS 2021 and 2024"'),
            ("S-DIM-004-2", "unchanged codes with values of 2027", "PL21", 2027, '"NUTS 2021, 2024 and 2027"'),
            ("S-DIM-004-3", "country level", "PL", 2027, "empty"),
            ("S-DIM-004-3", "another country", "DE", 2025, "empty"),
            ("S-DIM-004-3", "a code that no version knows", "PL11", 2010, "empty"),
        ]:
            cases.same(scenario, words, found=lambda c=code, y=year: version(c, y), expected=result)
        cases.same(
            "S-DIM-004-2",
            "one row per series, the columns of before and the new one",
            found=lambda: (len(found), {row["points"] for row in found.values()}, list(found["PL", 2027])),
            expected=(len(SERIES) + 1, {2}, [*OLD, "nuts_version"]),
        )

        def next_day() -> str:
            """The next build replaces only the rows of one block, in the table that has the column now."""
            before = store.rows("gold.dim_series")
            tables(store, "poc_dim_series", waiting_blocks=waiting, changed_blocks=[HOLDER])
            after = store.rows("gold.dim_series")
            filled = sum(row["nuts_version"] is not None for row in after)
            return f"{filled} series with a version, {'the same' if after == before else 'other'} rows"

        cases.same(
            "S-DIM-004-4",
            "table of before, then one block",
            found=next_day,
            expected="6 series with a version, the same rows",
        )
        other = {**found["PL11", 2010], "geography_source_code": "PLX9"}
        cases.same(
            "S-DIM-004-1",
            "Polish regions without a version",
            found=lambda: said([*found.values(), other, other]),
            expected="without a NUTS version: 3 series of eurostat (PL11, PLX9)",
        )
        cases.same(
            "S-DIM-004-3",
            "countries are not reported",
            found=lambda: said([found["PL", 2027], found["DE", 2025], found["PLR", 2025], found["PL21", 2025]]),
            expected="nothing reported",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
