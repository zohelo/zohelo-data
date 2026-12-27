"""Scenario check of KITS-001: first published values are kept from now on.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/first_values/keep.py. The list
warehouse/first_values/series.yaml comes finished from the architect. The step runs against the temporary store; the
tables of Gold hold one series of the list for Poland and what must not be kept: another area, a part of the total, a
measure that is not on the list. One line in warehouse/first_values/steps.yaml, daily, starts it.
"""

from __future__ import annotations

import ast
from datetime import date
import importlib
from pathlib import Path
import re
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.store import Store

PROVES = ["warehouse/first_values/keep.py", "warehouse/first_values/steps.yaml", "warehouse/first_values/series.yaml"]
ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "warehouse" / "first_values"
GDP = "gus_dbw:1038_16_389_3:389"
CODES = {"A", "Q", "M"}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.first_values.keep")


def fact(value: float, version: str, series: str = "total", **more: Any) -> dict[str, Any]:
    """One row of a table of facts, as warehouse/observations.py writes it (FACT_COLUMNS)."""
    row = {"date_key": date(2026, 7, 1), "value": value, "unit_key": "index_py_100", "observation_status_key": "A"}
    row |= {"series_key": series, "measure_key": GDP, "geography_key": "PL", "indicator_sk": 1, "geography_sk": 1}
    row |= {"breakdown_sk": 1, "source_sk": 1, "unit_sk": 1, "source_system": "gus_dbw", "block_id": "1038_16_389_3"}
    row |= {"gold_block": "rule:gus_dbw:1038", "frequency": "Q", "period_label": "2026-Q3"}
    return row | {"source_version": version, "raw_sha256": f"file of {version[:8]}"} | more


def gold(store: Store, value: float, version: str, *more: dict[str, Any]) -> None:
    """Gold after a load."""
    others = [
        fact(1.0, version, "women"),
        fact(2.0, version, geography_key="TERC:14"),
        fact(3.0, version, "other", measure_key="gus_dbw:9_9_9_9:9"),
    ]
    store.put("gold.fact_economy_quarterly", [fact(value, version), *others, *more])
    subjects = [
        {"measure_key": key, "subject_area": "economy", "frequencies": "|Q|"} for key in (GDP, "gus_dbw:9_9_9_9:9")
    ]
    store.put("gold.dim_indicator", subjects)
    keys = {"total": (GDP, True), "women": (GDP, False), "other": ("gus_dbw:9_9_9_9:9", True), "second": (GDP, True)}
    lines = [{"series_key": key, "measure_key": code, "is_total": whole} for key, (code, whole) in keys.items()]
    store.put("gold.dim_series", lines)


def held(store: Store) -> list[str]:
    """The kept rows in words, the oldest first."""
    rows = sorted(store.rows("meta.first_published_value"), key=lambda row: (row["period"], row["seen"]))
    end = [row["replaced"] or "empty" for row in rows]
    return [f"{row['value']}, seen {row['seen']}, replaced {last}" for row, last in zip(rows, end, strict=True)]


def counted(rows: list[str]) -> str:
    """The kept rows in one line, with their number."""
    return f"{len(rows)} row{'' if len(rows) == 1 else 's'}: {'; '.join(rows)}"


def functions_that_delete() -> str:
    """Functions and requests in the folder that take rows or tables away."""
    found = []
    for path in sorted(FOLDER.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            name = node.name if isinstance(node, ast.FunctionDef) else ""
            name = node.func.attr if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) else name
            if re.search(r"delete|remove_row|drop_table|purge|truncate", name):
                found.append(name)
        found += re.findall(r"(?i)\bdelete\s+from\b|\bdrop\s+table\b", text)
    if not list(FOLDER.glob("keep.py")):
        raise FileNotFoundError("warehouse/first_values/keep.py")
    return f"{len(found)} functions" + (f": {found}" if found else "")


def listed() -> str:
    """The list: are all entries whole, and are there as many as wanted?"""
    entries = program().series()
    raw = yaml.safe_load((FOLDER / "series.yaml").read_text(encoding="utf-8"))
    if [entry["code"] for entry in entries] != [entry["code"] for entry in raw]:
        return "series() does not give what stands in series.yaml"
    poor = [entry for entry in entries if not all(entry.get(name) for name in ("source", "code", "reason"))]
    poor += [entry for entry in entries if entry["code"].split(":")[0] != entry["source"]]
    poor += [entry for entry in entries if "row" in entry and entry["row"][0] not in CODES]
    if poor or len({entry["code"] for entry in entries}) != len(entries):
        return f"not whole or double: {poor[:3]}"
    return "40 to 60 entries" if 40 <= len(entries) <= 60 else f"{len(entries)} entries"


def rows_of_changes() -> list[int]:
    """What changes() makes of values that are older, equal or of another period."""
    row = {"series": GDP, "area": "PL", "period": "2026-Q3", "value": 3.8, "seen": "2027-01-29", "replaced": ""}
    kept = [row | {"value": 3.7, "seen": "2026-12-29", "replaced": "2027-01-29"}, row]
    new = [
        row | {"value": 3.7, "seen": "2026-12-29"},  # an old file, loaded again
        row | {"seen": "2027-02-28"},
        row | {"value": 3.9, "seen": "2027-02-28", "period": "2026-Q4"},
    ]
    return [len(part) for one in new for part in program().changes(kept, [one])]


def main() -> int:
    """All scenarios of KITS-001."""
    cases = Cases()
    one, two, three, four, five = (f"S-KITS-001-{number}" for number in range(1, 6))
    cases.same(four, "delete", found=functions_that_delete, expected="0 functions")
    cases.same(five, "series.yaml", found=listed, expected="40 to 60 entries")
    steps = "warehouse/first_values/steps.yaml"
    line = "warehouse.first_values.keep:main, daily"
    cases.same(one, "the step", found=lambda: step(steps, "gold.first_values"), expected=line)
    cases.same(three, "old, equal, other period", found=rows_of_changes, expected=[0, 0, 0, 0, 1, 0])
    if not (FOLDER / "keep.py").exists():  # the store takes a minute and could show nothing
        for scenario in (one, two, three):
            cases.same(scenario, "in the store", found="no program", expected="a program")
        return cases.end()
    with Store() as store:

        def after(value: float, version: str, *more: dict[str, Any]) -> list[str]:
            gold(store, value, version, *more)
            if program().main():
                return ["the step failed"]
            return held(store)

        cases.same(
            one,
            "GDP Q3 2026 = 3.7 on 2026-12-29, 1 row",
            found=lambda: counted(after(3.7, "20261229T080000Z")),
            expected="1 row: 3.7, seen 2026-12-29, replaced empty",
        )
        cases.same(
            one,
            "the original file",
            found=lambda: store.rows("meta.first_published_value", "series", "area", "period", "raw_sha256"),
            expected=[{"series": GDP, "area": "PL", "period": "2026-Q3", "raw_sha256": "file of 20261229"}],
        )
        both = ["3.7, seen 2026-12-29, replaced 2027-01-29", "3.8, seen 2027-01-29, replaced empty"]
        cases.same(two, "3.7 then 3.8 on 2027-01-29", found=lambda: after(3.8, "20270129T080000Z"), expected=both)
        first_row = lambda: f"{len(held(store))} rows; first: {held(store)[0].split(', ')[2]}"  # noqa: E731
        cases.same(two, "the first row", found=first_row, expected="2 rows; first: replaced 2027-01-29")
        cases.same(three, "3.8 again, 0 rows", found=lambda: after(3.8, "20270228T080000Z"), expected=both)
        second = fact(9.9, "20270329T080000Z", "second")
        doubtful = "two values for one period"
        cases.same(three, doubtful, found=lambda: after(4.0, "20270329T080000Z", second), expected=both)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
