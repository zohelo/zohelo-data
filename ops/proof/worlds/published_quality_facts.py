"""What the checks of PUBL-005 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
import importlib
import json
from pathlib import Path
from typing import Any

import jsonschema

from ops.proof.publishing import Publishing, gold, rows_of, rules, value

ROOT = Path(__file__).resolve().parents[3]
KPI = "unemployment_rate"
MONTH, YEAR = "eurostat:UNE_RT_M:PC_ACT:TOTAL", "eurostat:UNE_RT_A:PC_ACT"
STATE = {"checked": "2026-12-27", "publisher_date": "2026-12-23", "late": False}


def facts(values: list[dict], state: dict[str, Any] | None = None, change: Callable[[dict], Any] | None = None) -> Any:
    """The facts for these values."""
    rows = rows_of(KPI, values)
    for row in rows:
        if change:
            change(row)
    return importlib.import_module("warehouse.publish_parts.quality_facts").facts(rows, STATE | (state or {}))


def months(*left_out: str, area: str = "PL", first: int = 2010, last: int = 2016) -> list[dict]:
    """A monthly value for every month of these years."""
    periods = [f"{year}-{month:02d}" for year in range(first, last + 1) for month in range(1, 13)]
    return [value(KPI, MONTH, area, period, 5.0) for period in periods if period not in left_out]


def said(name: str, found: dict[str, Any]) -> str:
    """One fact as it stands in the file."""
    return f'"{name}": {json.dumps(found[name], separators=(",", ":"))}'


def every_frequency() -> list[str]:
    """Gaps in years, half-years and quarters; days have none."""
    periods = ("2020", "2022", "2020-S1", "2021-S2", "2020-Q1", "2021-Q1", "2021-12-24", "2021-12-28")
    return list(facts([value(KPI, YEAR, "PL", period, 5.0) for period in periods])["missing"])


def new_base(row: dict[str, Any]) -> None:
    """The publisher changes the base in 2026."""
    row["unit_published"] = "index_2025_100" if row["year"] >= 2026 else "index_2015_100"


def breaks() -> str:
    """A new base in two areas, and a break that the publisher marks in one of them."""
    values = [*months(first=2025, last=2026), *months(first=2025, last=2026, area="DE")]
    marked = [{**item, "status": "break"} if item["period"] == "2025-04" else item for item in values]
    return f"{said('breaks', facts(values, change=new_base))} then {json.dumps(facts(marked)['breaks'])}"


def one_break() -> str:
    """The new base alone."""
    return said("breaks", facts(months(first=2025, last=2026), change=new_base))


def newest(*periods: str) -> str:
    """The newest of these periods."""
    return str(facts([value(KPI, YEAR, "PL", period, 5.0) for period in periods])["newest"])


def unknown(name: str, empty: Any) -> str:
    """A fact that nobody knows, and why."""
    found = facts(months(), {name: empty})
    return f'{json.dumps(found[name])}, "{found["why"].get(name)}", {len(found["why"])} reason'


def known() -> list[Any]:
    """All three facts are known."""
    found = facts(months())
    return [found["publisher_date"], found["checked"], found["late"], found["why"]]


def in_run() -> dict[str, Any]:
    """The facts in the file that a run of the pipeline writes."""
    late = [
        {"source": "eurostat", "dataset": "", "state": "good"},
        {"source": "eurostat", "dataset": "UNE_RT_M", "state": "late"},
        {"source": "world_bank_wdi", "dataset": "", "state": "ended"},
    ]
    values = [*months("2015-03"), value(KPI, "world_bank_wdi:SL.UEM.TOTL.ZS", "PL", "2025", 3.0)]
    values.append(value(KPI, "ilostat:une_deap_sex_age_rt_a:PC:AGE_YTHADULT_YGE15", "PL", "2025", 3.0))
    with rules(), Publishing(values) as run:
        days = [("20261222T080000Z", 26), ("20261223T080000Z", 25), ("r12", 24), (None, 20)]
        held = run.tables.held["gold.coverage"].to_pylist()
        held = [row for row in held if row["source"] != "eurostat"]
        held += [
            {"source": "eurostat", "checked_at": datetime(2026, 12, day, 5, tzinfo=UTC), "published_version": version}
            for version, day in days
        ]
        run.tables.held["gold.coverage"] = type(run.tables.held["gold.coverage"]).from_pylist(held)
        run.files.put("lake", "_control/state/late.json", json.dumps(late).encode())
        run.start()
        found = run.v3(f"kpi/{KPI}.json")
        schema = json.loads((ROOT / "warehouse/published/schemas/v3/kpi.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(found, schema)
        of_source = {entry["source"]: entry["quality"] for entry in found["sources"]}
        del found["sources"][0]["quality"]
        try:
            jsonschema.validate(found, schema)
            of_source["schema"] = "taken"
        except jsonschema.ValidationError:
            of_source["schema"] = "refused"
        return of_source


def no_file() -> str:
    """There is no late.json yet."""
    with Publishing([]) as run:
        run.tables.held.update({k: v for k, v in gold([]).items() if k not in run.tables.held})
        found = importlib.import_module("warehouse.publish_parts.quality_facts").states({"eurostat"})
        return str(found["eurostat"])
