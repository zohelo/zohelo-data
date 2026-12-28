"""What the checks of CAT-011 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any

from ops.proof.stand_in import stand_in
from ops.proof.store import Store
from ops.proof.tables import tables

FILES = {"warehouse/models/gold/dim_dataset.sql": "gold.dim_dataset"}
FILES |= {"warehouse/models/gold/poc_dim_measure.sql": "gold.dim_measure"}
LANDED = "20261101T000000Z__20261102T000000Z.xml"  # what coverage holds as a name for most single files


def covered(source: str, block: str, name: str, rows: int = 5) -> dict[str, Any]:
    """One row of gold.coverage."""
    row = {"source": source, "block_id": block, "block_name": name, "published_version": "1", "landed_version": "1"}
    row |= {"in_bronze": True, "in_silver": True, "silver_rows": rows, "status": "loaded", "reason": ""}
    return row | {"checked_at": "2026-12-24 00:00:00"}


def measure(key: str, dataset: str, name: str | None) -> dict[str, Any]:
    """One row of dim_measure."""
    source, block = dataset.split(":")
    row = {"measure_key": key, "dataset_key": dataset, "source_system": source, "block_id": block, "block_name": name}
    return row | {"measure_name": key, "measure_codes": "x", "unit_key": "pct", "status": "activated"}


def built(store: Store) -> list[dict[str, Any]]:
    """The table dim_dataset, wherever it stands."""
    store.put(
        "gold.coverage",
        [
            covered("gus_dbw", "1_2_3_2023_45_pl", "Prices (2023)"),
            covered("gus_dbw", "1_2_3_2024_45_pl", "Prices (2024)", 7),
            covered("gus_dbw", "7_8_9_4_2022_pl", "Wages (2022)"),
            covered("gus_dbw", "7_8_9_5_pl", "Rents"),
            covered("eurostat", "une_rt_m", ""),
            covered("x", "block_1", LANDED),
        ],
    )
    store.put("silver.eurostat_dataflows", [{"dataset_id": "UNE_RT_M", "name_en": "Unemployment", "name_pl": "B"}])
    for group in ("gold", "meta"):  # the list moves from gold to meta by another issue
        store.put(
            f"{group}.source", [{"source_key": key, "name_en": f"The {key}", "name_pl": key} for key in ("x", "y")]
        )
    names = [("gus_dbw:1_2_3_45", "Prices"), ("gus_dbw:7_8_9_4", "Wages"), ("x:block_1", "B"), ("x:block_9", "Nine")]
    keys = [measure(f"{dataset}:{n}", dataset, name) for dataset, name in names for n in (1, 2)]
    for group in ("gold", "gold_stage"):  # as this one does
        store.put(f"{group}.dim_measure", [*keys, measure("y:block_2:1", "y:block_2", None)])
    store.build("dim_dataset")
    from ingestion.common.r2 import catalog

    place = "meta.dataset" if catalog().table_exists("meta.dataset") else "gold.dim_dataset"
    return sorted(store.rows(place), key=lambda row: str(row["dataset_key"]))


def step(measures: list[str], datasets: list[str], names: dict[str, str] | None = None) -> tuple[int, str]:
    """The answer of the step and what it prints."""
    places = names or FILES
    out = io.StringIO()
    held = {
        places["warehouse/models/gold/poc_dim_measure.sql"]: [
            {"measure_key": f"{key}:{n}", "dataset_key": key} for n, key in enumerate(measures)
        ],
        places["warehouse/models/gold/dim_dataset.sql"]: [{"dataset_key": key, "name": "x"} for key in datasets],
    }
    with (
        stand_in("warehouse.catalogue.links", models=lambda _root: places),
        tables(held),
        contextlib.redirect_stdout(out),
    ):
        code = importlib.import_module("warehouse.catalogue.measure_dataset").main()
    return code, out.getvalue().strip()
