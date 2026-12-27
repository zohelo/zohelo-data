"""Scenario check of PUBL-017: publishing takes its rules from ops/checks and not from ops/repo_check.py.

Written by the architect before the code. The import lines are read from the program files, so it does not matter
whether they stand at the top of a file or inside a function.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

from ops import repo_check
from ops.proof.cases import Cases

PARTS = [
    "warehouse/publish_parts/rules.py",
    "warehouse/publish_parts/files_v2.py",
    "warehouse/publish_parts/lists_v2.py",
]
PROVES = ["warehouse/publish_parts/*.py", "ops/checks/published.py", "ops/checks/briefs.py"]
RULES = {
    "_schema_problems",
    "published_v2_problems",
    "brief_change",
    "brief_change_unit",
    "brief_extreme",
    "period_ordinal",
}
ROOT = Path(__file__).resolve().parents[3]


def taken() -> list[tuple[str, str]]:
    """Every name that the parts of publishing import, with the module that it comes from."""
    pairs = []
    for path in PARTS:
        for node in ast.walk(ast.parse((ROOT / path).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                pairs += [(node.module or "", alias.name) for alias in node.names]
            elif isinstance(node, ast.Import):
                pairs += [(alias.name, "") for alias in node.names]
    return pairs


def old_place() -> str:
    """How many imports still name the check of the repository."""
    found = [pair for pair in taken() if "repo_check" in ".".join(pair)]
    return f"{len(found)} matches"


def same_rules() -> str:
    """Each of the six rules is imported from a file of ops/checks and is the rule that the repository check uses."""
    places = {name: module for module, name in taken() if module.startswith("ops.checks") and name in RULES}
    if places.keys() != RULES:
        return f"not imported from ops/checks: {', '.join(sorted(RULES - places.keys()))}"
    other = [
        n for n, module in places.items() if getattr(importlib.import_module(module), n) is not getattr(repo_check, n)
    ]
    return f"another object: {', '.join(sorted(other))}" if other else "same object"


if __name__ == "__main__":
    cases = Cases()
    cases.same("S-PUBL-017-1", "the import lines of publishing", found=old_place, expected="0 matches")
    cases.same("S-PUBL-017-2", "period_ordinal and the five other rules", found=same_rules, expected="same object")
    raise SystemExit(cases.end())
