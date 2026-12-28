"""Scenario check of QUAL-007: publishers are compared with each other. Nothing is changed.

Written by the architect before the code. warehouse/quality/differ_limits.yaml is LIMITS below: "default" is the
limit in
percent for every KPI that is not named; a KPI may have its own number or the words "other definition".
warehouse/quality/publishers_differ.py holds

    FILE = "_control/publishers_differ.json"        a list of the entries of differences(), in the lakehouse bucket

    percent(a: float, b: float) -> float
        The difference as a share of the larger of the two sizes, in percent with 2 decimals; 0.0 for 0 and 0.
    differences(series: dict[str, dict[str, float]], limits: dict) -> list[dict]
        series: as warehouse.quality.jump.published() answers, .assembly/agreed/warehouse/quality/jump.py. Two series
        belong together when KPI, area and members are equal and the source is not; every pair of sources is compared,
        in the periods that both have. A pair with a difference above the limit (equal to it is allowed) gives one
        entry: {"kpi", "area", "members", "period", "percent", "periods", "values": {<source>: <value>, <source>:
        <value>}}.
        period is the newest one above the limit, percent and values are those of this period, periods counts how many
        are above it. The order: KPI, area, members, then the two sources.
    main()
        Writes FILE with r2.storage_client() (from ingestion.common import r2) and prints "pairs of publishers that
        differ: 2".

warehouse/quality/steps.yaml: quality.publishers_differ: {run: "warehouse.quality.publishers_differ:main", when: weekly}
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = [
    "warehouse/quality/publishers_differ.py",
    "warehouse/quality/differ_limits.yaml",
    "warehouse/quality/steps.yaml",
]
LIMITS = {"default": 0.5, "unemployment_rate": "other definition"}
Values = dict[str, float]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.quality.publishers_differ")


def pair(kpi: str, gus: Values, eurostat: Values) -> dict[str, Values]:
    """The series of two publishers for Poland."""
    return {f"{kpi}|gus|PL|": gus, f"{kpi}|eurostat|PL|": eurostat}


def listed(kpi: str, gus: Values, eurostat: Values, limits: dict[str, Any] | None = None) -> str:
    """What becomes of the pair, in the words of the issue."""
    found = module().differences(pair(kpi, gus, eurostat), limits or LIMITS)
    if not found:
        return "not compared" if (limits or LIMITS).get(kpi) == "other definition" else "not listed"
    values = {"gus": gus[found[0]["period"]], "eurostat": eurostat[found[0]["period"]]}
    return f"listed: {'both values' if found[0]['values'] == values else found[0]['values']}"


def main() -> int:
    """All scenarios of QUAL-007."""
    cases = Cases()
    cases.same(
        "S-QUAL-007-1",
        "0.29 percent",
        found=lambda: (module().percent(37.49, 37.60), listed("population", {"2026": 37.49}, {"2026": 37.60})),
        expected=(0.29, "not listed"),
    )
    cases.same(
        "S-QUAL-007-1",
        "exactly the limit",
        found=lambda: listed("population", {"2026": 199.0}, {"2026": 200.0}),
        expected="not listed",
    )
    cases.same(
        "S-QUAL-007-1",
        "numbers below 0, and 0",
        found=lambda: [module().percent(*two) for two in ((-2.0, 2.0), (-1.0, -2.0), (0.0, 0.0), (0.0, 3.0))],
        expected=[200.0, 50.0, 0.0, 100.0],
    )
    cases.same(
        "S-QUAL-007-2",
        "other definition",
        found=lambda: listed("unemployment_rate", {"2026": 5.0}, {"2026": 2.9}),
        expected="not compared",
    )
    cases.same(
        "S-QUAL-007-2",
        "the list of limits",
        found=lambda: yaml.safe_load(
            (Path(__file__).resolve().parents[3] / "warehouse/quality/differ_limits.yaml").read_text(encoding="utf-8")
        ),
        expected=LIMITS,
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
