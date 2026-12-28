"""Scenario check of LOAD-014: the tables that an earlier program left behind say so.

Written by the architect before the change. The descriptions are facts of this repository ("by retired code" in the same
files), written by the architect in TEXTS below; copy them as they are. It relies on nothing else.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

FOLDER = "warehouse/models/bronze"
PROVES = [f"{FOLDER}/{name}.yml" for name in ("gugik_prg", "gus_teryt", "nbp", "world_bank_wdi")]
ROOT = Path(__file__).resolve().parents[3]
BOUNDARIES = "Left by an earlier program and no longer loaded. Use prg_boundaries."
RECORDS = "Left by an earlier program and no longer loaded. Use teryt_records."
QUOTES = "Left by an earlier program and no longer loaded. Use nbp_observations."
VALUES = "Left by an earlier program and no longer loaded. Use wdi_bulk_observations."
OTHERS = "Left by an earlier program and no longer loaded. Use wdi_bulk_metadata."
TEXTS = {
    "gugik_prg": dict.fromkeys(
        ["prg_country", "prg_voivodeships", "prg_counties", "prg_municipalities", "prg_surface_areas"], BOUNDARIES
    ),
    "gus_teryt": dict.fromkeys(["teryt_terc", "teryt_simc", "teryt_ulic"], RECORDS),
    "nbp": dict.fromkeys(
        [
            "nbp_exchange_rates_table_a",
            "nbp_exchange_rates_table_b",
            "nbp_exchange_rates_table_c",
            "nbp_gold_prices",
        ],
        QUOTES,
    ),
    "world_bank_wdi": {
        "wdi_data": VALUES,
        **dict.fromkeys(["wdi_country", "wdi_series", "wdi_country_series", "wdi_footnote", "wdi_series_time"], OTHERS),
    },
}
OTHER_TABLES = {"gugik_prg": 4, "gus_teryt": 2, "nbp": 2, "world_bank_wdi": 3}


def tables(name: str) -> dict[str, Any]:
    """The tables of one file with their descriptions."""
    content = yaml.safe_load((ROOT / FOLDER / f"{name}.yml").read_text(encoding="utf-8"))
    return {
        f"{source['schema']}.{table['name']}": table.get("description")
        for source in content["sources"]
        for table in source["tables"]
    }


def old() -> str:
    """The tables whose text is not the one above."""
    wrong = [
        table
        for name, texts in TEXTS.items()
        for table, text in texts.items()
        if tables(name).get(f"bronze.{table}") != text
    ]
    return "18 of 18" if not wrong else f"other: {wrong}"


def others() -> str:
    """All tables of the four files are there and none is without a text."""
    missing = [table for name in TEXTS for table, text in tables(name).items() if not text]
    kept = all(len(tables(name)) == len(TEXTS[name]) + number for name, number in OTHER_TABLES.items())
    return f"{len(missing)} missing" if kept else "a table is gone or new"


def main() -> int:
    """All scenarios of LOAD-014."""
    cases = Cases()
    cases.same("S-LOAD-014-1", "18 old tables", found=old, expected="18 of 18")
    cases.same("S-LOAD-014-2", "the four files", found=others, expected="0 missing")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
