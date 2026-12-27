"""Observations of made-up sources in the temporary store, for proofs of the shared lists that Gold makes from them.

    with Store() as store, Product() as product:
        waiting = put_observations(store, [observation("ilostat", unit_code="widgets", unit_name="widgets")])
        tables(store, "unit", "unit_map", "poc_dim_unit", waiting_blocks=waiting)

The shared lists read the Gold blocks of about 120 sources. All rows of a proof stand in one of them, whatever source
they name, and the others are declared as waiting, which the product allows for a source before its first load.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
import re
from typing import Any

from ops.proof import store as stores

HOLDER = "poc_build_nbp_prices"  # the block that holds the rows; its table is gold_stage.build_nbp_prices
TEXTS = (
    "source_system", "block_id", "block_name", "measure_key", "measure_name", "measure_codes", "unit_code", "unit_name",
    "geography_source_code", "geography_key", "frequency", "period_label", "breakdown_json", "breakdown_label_json",
    "sex_code", "observation_status_key", "source_version", "raw_sha256",
)  # fmt: skip


def observation(source: str, **fields: Any) -> dict[str, Any]:
    """One row of a Gold block as warehouse/models/gold_stage/poc_build_<source>.sql writes it."""
    block, measure = fields.get("block_id", "sample"), fields.pop("measure", "value")
    return {
        "source_system": source, "block_id": block, "block_name": f"Block {block}",
        "measure_key": f"{source}:{block}:{measure}", "measure_name": f"Measure {measure}", "measure_codes": measure,
        "unit_code": "number", "unit_name": "number", "geography_source_code": "PL", "geography_key": "PL",
        "frequency": "A", "date_key": date(2025, 1, 1), "period_label": "2025", "breakdown_json": "{}",
        "breakdown_label_json": None, "sex_code": None, "is_total": True, "value": 1.0,
        "observation_status_key": "ok", "source_version": "20260101T000000Z", "raw_sha256": "0" * 64, **fields,
    }  # fmt: skip


def put_observations(store: stores.Store, rows: Iterable[dict[str, Any]]) -> list[str]:
    """Makes the block with these rows; gives the names of all other blocks, for the setting `waiting_blocks`."""
    import pyarrow as pa

    columns = [*((name, pa.string()) for name in TEXTS), ("date_key", pa.date32()), ("is_total", pa.bool_())]
    store.put(f"gold_stage.{HOLDER.removeprefix('poc_')}", rows, pa.schema([*columns, ("value", pa.float64())]))
    folder = stores.ROOT / "warehouse" / "macros" / "sources"
    texts = [path.read_text(encoding="utf-8") for path in sorted(folder.glob("*.sql"))]
    blocks = {name for text in texts for name in re.findall(r"'block_model':\s*'(\w+)'", text)}
    return sorted(blocks - {HOLDER})
