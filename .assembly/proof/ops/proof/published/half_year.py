"""Scenario check of PUBL-009: half-yearly KPIs.

Written by the architect before the code, with the name of .assembly/agreed/warehouse/publish_parts/half_year.py: copy
that file as it stands and fill in its function. What is settled here:

- content() of kpi_v3.py takes the rows with the frequency S as series with "frequency": "S" and the periods of
  half_year.period(). Everything else of the file stays as it is.
- Nothing of the second form changes: a half-yearly value never reaches 06_published/v2/.
"""

from __future__ import annotations

from datetime import date
import importlib
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.publishing import Publishing, rows_of, rules, value

PROVES = ["warehouse/publish_parts/half_year.py", "warehouse/publish_parts/kpi_v3.py"]
KPI = "unemployment_rate"
HALF, YEAR, QUARTER = "eurostat:NRG_PC_204:KWH", "eurostat:UNE_RT_A:PC_ACT", "eurostat:UNE_RT_Q:PC_ACT:Y15-74"
OTHERS = [
    value(KPI, YEAR, "PL", "2025", 3.1),
    value(KPI, QUARTER, "PL", "2026-Q1", 3.2),
    value(KPI, "eurostat:UNE_RT_M:PC_ACT:TOTAL", "PL", "2026-02", 3.3),
]
PRICES = [value(KPI, HALF, "PL", "2025-S2", 0.24), value(KPI, HALF, "PL", "2026-S1", 0.25)]


def content(values: list[dict]) -> list[dict[str, Any]]:
    """The series of the file."""
    program = importlib.import_module("warehouse.publish_parts.kpi_v3")
    return list(program.content(KPI, rows_of(KPI, values), {"eurostat": "2026-12-23"})["series"])


def first_half() -> str:
    """The newest period and the frequency of the half-yearly series."""
    found = [entry for entry in content([*OTHERS, *PRICES]) if entry["dataset"] == "NRG_PC_204"]
    return ", ".join(json.dumps(text) for text in (found[0]["periods"][-1], found[0]["frequency"]))


def whole() -> list[Any]:
    """All series, short."""
    return [[entry["frequency"], entry["periods"], entry["values"]] for entry in content([*OTHERS, *PRICES])]


def days() -> list[str]:
    """The name of the half-year for some days."""
    program = importlib.import_module("warehouse.publish_parts.half_year")
    return [program.period(day) for day in (date(2026, 1, 1), date(2026, 6, 30), date(2026, 7, 1), date(2025, 12, 31))]


def published(values: list[dict]) -> tuple[dict[str, Any], str]:
    """The files of the second form, and the frequencies in the third."""
    with rules(), Publishing(values) as run:
        run.start()
        second = {key: run.json(key) for key in run.keys("06_published/v2/")}
        third = {entry["frequency"] for entry in run.v3(f"kpi/{KPI}.json")["series"]}
        return second, "".join(sorted(third))


def same_second_form() -> str:
    """Both runs, with and without half-years."""
    before, _ = published(OTHERS)
    after, letters = published([*OTHERS, *PRICES])
    changed = [key for key in before | after if _still(before.get(key)) != _still(after.get(key))]
    return f"{len(changed)} differences in {len(after)} files, v3 has {letters}"


def _still(held: Any) -> str:
    """The content without the times of the run."""
    if isinstance(held, dict):
        held = {
            name: json.loads(_still(part)) for name, part in held.items() if name not in ("loaded_at", "generated_at")
        }
    elif isinstance(held, list):
        held = [json.loads(_still(part)) for part in held]
    return json.dumps(held, sort_keys=True)


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two = "S-PUBL-009-1", "S-PUBL-009-2"
    with rules():
        cases.same(one, "first half of 2026", found=first_half, expected='"2026-S1", "S"')
        cases.same(
            one,
            "all series",
            found=whole,
            expected=[
                ["S", ["2025-S2", "2026-S1"], [0.24, 0.25]],
                ["A", ["2025"], [3.1]],
                ["M", ["2026-02"], [3.3]],
                ["Q", ["2026-Q1"], [3.2]],
            ],
        )
    cases.same(one, "four days", found=days, expected=["2026-S1", "2026-S1", "2026-S2", "2025-S2"])
    cases.same(two, "v2", found=same_second_form, expected="0 differences in 7 files, v3 has AMQS")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
