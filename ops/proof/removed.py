"""Proves that old models of Gold are gone and nothing is left of them: for the issues that remove tables.

    from ops.proof.removed import Removal, prove

    raise SystemExit(prove("FACTS-030", Removal(models=..., stays=..., new=...)))

The project is read once by dbt (`dbt parse`, no store and no data). A description or a test of a missing model is a
warning there, a model that reads a missing one is an error. The rows of the new tables can only change when a new
table reads an old one, on its own or through other models; the check follows every new table back to its sources.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
import json
import re
import subprocess
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import ROOT, environment

WAREHOUSE = ROOT / "warehouse"
COMMENT = re.compile(r"\{#.*?#\}|--[^\n]*", re.S)
MISSING = re.compile(r"did not find matching node|depends on a node named|was not found|unused configuration", re.I)


@dataclass(frozen=True)
class Removal:
    """The models that go, what else their description files describe, and the new tables that hold the rows."""

    models: list[str]
    stays: Mapping[str, int]  # model described in the same files -> number of its tests
    new: list[str] = field(default_factory=list)


def named(models: list[str]) -> list[str]:
    """Places that still read or describe one of the models. Comments in programs do not count.

    Describes: the whole word in a description file of warehouse/models/gold. Reads: ref('<model>') or gold.<model> in
    a .sql or .py file of warehouse/, or in a description file of another folder.
    """
    names = "|".join(models)
    word = re.compile(rf"\b({names})\b")
    read = re.compile(rf"ref\(\s*['\"]({names})['\"]|\bgold[\"']?\.[\"']?({names})\b")
    found = []
    for path in sorted(WAREHOUSE.rglob("*")):
        if path.suffix not in {".sql", ".py", ".yml"} or {"target", "logs", "dbt_packages"} & set(path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        described = path.suffix == ".yml" and path.is_relative_to(WAREHOUSE / "models" / "gold")
        text = COMMENT.sub("", text) if path.suffix == ".sql" else text
        found += [str(path.relative_to(ROOT))] * len((word if described else read).findall(text))
    return found


class Project:
    """What dbt says about the project as it is now."""

    @cached_property
    def printed(self) -> str:
        """Reads the whole project anew and gives what dbt printed."""
        command = "dbt parse --target prod --no-partial-parse --no-use-colors --project-dir . --profiles-dir ."
        done = subprocess.run(
            command.split(), cwd=WAREHOUSE, env=environment(), capture_output=True, text=True, timeout=200, check=False
        )
        return f"{done.stdout}{done.stderr}\nended with {done.returncode}"

    @cached_property
    def nodes(self) -> dict[str, dict[str, Any]]:
        """Models and tests by their id; none when the project cannot be read."""
        if not self.printed.endswith("ended with 0"):
            return {}
        text = (WAREHOUSE / "target" / "manifest.json").read_text(encoding="utf-8")
        nodes: dict[str, dict[str, Any]] = json.loads(text)["nodes"]
        return nodes

    @cached_property
    def models(self) -> dict[str, dict[str, Any]]:
        """The models by name."""
        return {node["name"]: node for node in self.nodes.values() if node["resource_type"] == "model"}

    def missing(self, old: list[str]) -> str:
        """Errors of the project and warnings that name an old model; those have to be gone for the answer.

        A warning about a model that another issue removed is the matter of that issue.
        """
        there = [name for name in old if name in self.models]
        if there:
            return f"still built: {there}"
        word = re.compile(rf"\b({'|'.join(old)})\b")
        lines = [line for line in self.printed.splitlines() if MISSING.search(line) and word.search(line)]
        errors = 0 if self.nodes else 1
        said = f"{errors} errors, {len(lines)} warnings on missing models"
        return said if not errors and not lines else f"{said}: {(lines or [self.printed[-300:]])[0].strip()}"

    def tests(self, model: str) -> int:
        """The number of tests on a model; -1 when nothing describes it."""
        if not self.models.get(model, {}).get("description"):
            return -1
        own = self.models[model]["unique_id"]
        return sum(node.get("attached_node") == own for node in self.nodes.values())

    def lost(self, stays: Mapping[str, int]) -> list[str]:
        """Models of the same description files that lost their description or a test."""
        return [
            f"{name}: {self.tests(name)} tests instead of {number}"
            for name, number in stays.items()
            if self.tests(name) < number
        ]

    def differences(self, new: list[str], old: list[str]) -> str:
        """New tables that are missing or get rows from an old one; the old ones have to be gone for the answer."""
        there = [name for name in old if name in self.models]
        if there:
            return f"old tables beside the new ones: {there}"
        wrong = [name for name in new if name not in self.models or self._above(name) & set(old)]
        return f"{len(wrong)} differences" + (f": {wrong}" if wrong else "")

    def _above(self, name: str) -> set[str]:
        found: set[str] = set()
        open_ids = [self.models[name]["unique_id"]]
        while open_ids:
            for parent in self.nodes.get(open_ids.pop(), {}).get("depends_on", {}).get("nodes", []):
                if parent not in found:
                    found.add(parent)
                    open_ids.append(parent)
        return {parent.rsplit(".", 1)[-1] for parent in found}


def prove(issue: str, removal: Removal, matches: str, clean: str, unchanged: str) -> int:
    """All cases of one issue; the three texts are the results of its examples."""
    cases, project, old = Cases(), Project(), removal.models
    one, two, three = (f"S-{issue}-{number}" for number in (1, 2, 3))
    for model in old:
        cases.same(one, f"what reads or describes {model}", found=lambda model=model: _count([model]), expected=matches)
    cases.same(two, "the whole project", found=lambda: project.missing(old), expected=clean)
    cases.same(two, "what the same files say of other models", found=lambda: project.lost(removal.stays), expected=[])
    cases.same(
        three, "the rows of the new tables", found=lambda: project.differences(removal.new, old), expected=unchanged
    )
    return cases.end()


def _count(models: list[str]) -> str:
    found = named(models)
    return f"{len(found)} matches" + (f": {sorted(set(found))}" if found else "")
