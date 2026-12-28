"""What the checks of QUAL-005 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any

from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in

NAME = "unemployment_rate|eurostat|PL|"
KEPT = "_control/kpi_marks.json"
BEFORE = "_control/published_before/jump.json"
Values = dict[str, float]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.jump")


def year(*last: float, first: int = 1) -> Values:
    """The months of 2025, up and down by 0.6, 5.0 at the end; then the given values from 2026-01 on."""
    values = {f"2025-{month:02}": 5.0 if month % 2 == 0 else 5.6 for month in range(first, 13)}
    return values | {f"2026-{number:02}": value for number, value in enumerate(last, 1)}


def told(entries: list[dict[str, Any]]) -> str:
    """The marks in the words of the issue."""
    said = [
        f'"{e["mark"]}", {e["value"]}, before {e["before"]}, {"link" if e.get("link") else "no link"}' for e in entries
    ]
    return "; ".join(said) or "no mark"


def file(values: Values) -> dict[str, Any]:
    """The published file of a KPI with one monthly series, one with members and one of whole years."""
    periods = sorted(values)
    return {
        "kpi_key": "unemployment_rate",
        "frequency": "M",
        "unit_key": "pct",
        "periods": periods,
        "periods_by_frequency": {"A": ["2024", "2025"]},
        "series": [
            {"geography": "PL", "source_key": "eurostat", "members": {}, "values": [values[p] for p in periods]},
            {
                "geography": "PL",
                "source_key": "eurostat",
                "members": {"sex": "F", "age": "Y15"},
                "values": [None] * (len(periods) - 1) + [4.5],
            },
            {"geography": "DE", "source_key": "gus", "members": {}, "frequency": "A", "values": [3.0, 3.1]},
        ],
    }


def step(files: dict[str, Any], after: Any = None) -> tuple[str, Any]:
    """What the step prints and the file of marks, for a jump to 7.1.
    after: what else is done before the file is read."""
    out = io.StringIO()
    published = {
        "06_published/v2/kpi/unemployment_rate/series.json": file(year(7.1)),
        "06_published/v2/latest.json": {},
    }
    link = {"address": "05_archive/eurostat/une.tsv"}
    with (
        bucket(published | files) as held,
        stand_in("warehouse.observations_parts.origin", origin=lambda series, area, period: dict(link)),
        contextlib.redirect_stdout(out),
    ):
        module().main()
        if after:
            after()
        same = held.json(BEFORE) == module().published()
        return f"{out.getvalue().strip()}; the values are kept: {same}", held.json(KEPT)


def published() -> dict[str, Values]:
    """The published values of the file."""
    with bucket({"06_published/v2/kpi/unemployment_rate/series.json": file({"2026-01": 5.0, "2026-02": 5.5})}):
        return dict(module().published())
