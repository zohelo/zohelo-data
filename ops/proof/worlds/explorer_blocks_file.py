"""What the checks of EXPL-002 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any

from ops.proof.explorer_gold import BIRTHS, gold, rules
from ops.proof.small_files import Files, bucket
from ops.proof.tables import tables

BLOCKS = "06_published/portal/v1/blocks/"
NAMES = ("measure", "definition_en", "periods", "breakdowns", "keys", "combinations")
MANY = 300  # measures beside the three; each stands in a block of its own


def run(held: dict[str, Any], files: Files) -> tuple[str, list[str]]:
    """The step over these files: what it prints and the files that it wrote or changed."""
    before = dict(files)
    out = io.StringIO()
    with bucket(before) as stored, tables(held), rules(), contextlib.redirect_stdout(out):
        code = importlib.import_module("warehouse.explorer.blocks_file").main()
        files.clear()
        files.update(stored)
    if code:
        raise RuntimeError(f"it answers {code}: {out.getvalue()}")
    return out.getvalue().strip(), sorted(name for name in files if files[name] != before.get(name))


def block(held: dict[str, Any], key: str = BIRTHS) -> dict[str, Any]:
    """The file of one measure."""
    files = Files()
    run(held, files)
    return dict(files.json(f"{BLOCKS}{key}.json"))


def counties(count: int) -> dict[str, Any]:
    """Births in so many communes instead of voivodeships: the largest block."""
    held = gold()
    codes = [f"TERC:{2 * (number % 16 + 1):02}{number:05}" for number in range(count)]
    fact = held["gold.fact_population_annual"][0]
    held["gold.fact_population_annual"] = [
        fact | {"geography_key": code, "date_key": fact["date_key"].replace(year=year), "series_key": code}
        for code in codes
        for year in (2016, 2025)
    ]
    held["gold.dim_geography"] += [
        held["gold.dim_geography"][1]
        | {"geography_key": code, "name_pl": f"Gmina wiejska {code}", "name_en": f"Rural commune {code}"}
        | {"level_name": "gmina", "level": 3, "wojewodztwo_key": code[:7]}
        for code in codes
    ]
    return held
