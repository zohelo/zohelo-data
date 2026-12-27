"""Proof of OPER-002: the temporary store also builds Gold, block by block.

Written by the architect. One small GUS dataset, the population of Poland and two voivodeships in two years, goes the
whole way: original file, raw table, clean table, facts. The tables of other parts that the loader reads (areas, sex,
age) are loaded from small stored files.
"""

from __future__ import annotations

import io
import zipfile

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.store import Store, sample

PROVES = [
    "ops/proof/cases.py",
    "ops/proof/run.py",
    "ops/proof/store.py",
    "warehouse/entity.py",
    "warehouse/observations.py",
    "warehouse/observations_parts/*",
    "warehouse/entity/gold_*.sql",
    "warehouse/entity/dbw_observations.sql",
    "ingestion/to_bronze/gus_dbw/*",
    "ingestion/common/entity_tables.py",
]
SOURCE = "gus_dbw"
BLOCK = "1013_396_93_4"
TEXT = pa.string()


def original() -> bytes:
    """The two stored CSV files as the ZIP file GUS publishes."""
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        for name in (f"{BLOCK}_pl.csv", f"{BLOCK}_Slowniki.csv"):
            archive.writestr(name, sample(SOURCE, name))
    return body.getvalue()


def others(store: Store) -> str:
    """The tables of other parts."""
    said = store.put_sample("gold_stage.map_geography", SOURCE, "geography.csv")
    for name, key in (("map_sex", "sex_key"), ("map_age", "age_key")):
        columns = ("source_system", "source_dimension", "source_code", key, "match_type")
        store.put(f"gold_stage.{name}", [], pa.schema([(column, TEXT) for column in columns]))
    return said


def load(store: Store) -> str:
    """Original file to facts; what stands in the table of facts afterwards."""
    receipt = {"schema_version": 2}
    store.land(SOURCE, f"{BLOCK}_pl", original(), version="20241231T000000Z", extension="zip", receipt=receipt)
    store.step(SOURCE, "bronze.load")
    store.facts(SOURCE)
    return f"{len(store.rows('gold.fact_population_annual'))} rows in gold.fact_population_annual"


def values(store: Store) -> list[str]:
    """Area, year, unit, source and value of every fact."""
    columns = ("geography_key", "date_key", "unit_key", "source_system", "value")
    return [
        f"{r['geography_key']} {str(r['date_key'])[:4]} {r['unit_key']} {r['source_system']} {r['value']:.0f}"
        for r in store.rows("gold.fact_population_annual", *columns)
    ]


def again(store: Store) -> str:
    """The same block loaded a second time."""
    done = store.facts(SOURCE)
    return f"{done['built']} blocks written, {done['blocks_in_silver'] - done['todo']} unchanged"


def main() -> int:
    """All scenarios of OPER-002."""
    cases = Cases()
    with Store() as store:
        cases.same(
            "S-OPER-002-3",
            "the list of areas of another part",
            found=lambda: others(store),
            expected="gold_stage.map_geography loaded from the sample folder, 3 rows",
        )
        cases.same(
            "S-OPER-002-1",
            "3 areas x 2 years",
            found=lambda: load(store),
            expected="6 rows in gold.fact_population_annual",
        )
        cases.same(
            "S-OPER-002-1",
            "every value has area, year, unit and source",
            found=lambda: values(store),
            expected=[
                "PL 2023 osoba gus_dbw 37636508",
                "PL 2024 osoba gus_dbw 37489087",
                "TERC:02 2023 osoba gus_dbw 2888033",
                "TERC:02 2024 osoba gus_dbw 2880000",
                "TERC:04 2023 osoba gus_dbw 2006876",
                "TERC:04 2024 osoba gus_dbw 1996000",
            ],
        )
        cases.same(
            "S-OPER-002-2",
            "the second run",
            found=lambda: again(store),
            expected="0 blocks written, 1 unchanged",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
