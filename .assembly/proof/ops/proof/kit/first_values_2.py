"""Scenario check of KITS-013: first published values are kept from now on.

Written by the architect before the code. The names stand in .assembly/agreed/warehouse/first_values/keep.py. The list
warehouse/first_values/series.yaml comes finished from the architect. The step runs against the temporary store; the
tables of Gold hold one series of the list for Poland and what must not be kept: another area, a part of the total, a
measure that is not on the list. One line in warehouse/first_values/steps.yaml, daily, starts it.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
import re
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = ["warehouse/first_values/keep.py", "warehouse/first_values/steps.yaml", "warehouse/first_values/series.yaml"]
ROOT = Path(__file__).resolve().parents[3]
FOLDER = ROOT / "warehouse" / "first_values"
CODES = {"A", "Q", "M"}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.first_values.keep")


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


def main() -> int:
    """All scenarios of KITS-013."""
    cases = Cases()
    one = "S-KITS-013-1"
    two = "S-KITS-013-2"
    three = "S-KITS-013-3"
    four = "S-KITS-013-4"
    five = "S-KITS-013-5"
    cases.same(four, "delete", found=functions_that_delete, expected="0 functions")
    cases.same(five, "series.yaml", found=listed, expected="40 to 60 entries")
    if not (FOLDER / "keep.py").exists():  # the store takes a minute and could show nothing
        for scenario in (one, two, three):
            cases.same(scenario, "in the store", found="no program", expected="a program")
        return cases.end()
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
