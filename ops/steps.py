"""The steps of all parts, found by name (OPER-003).

Every steps.yaml of a part, and warehouse/warehouse.yaml under "steps", holds
    <step>: <module>:<function>
or, with more to say,
    <step>: {run: "<module>:<function>", after: <step>, when: <time>, at: <place of the build>}
The function takes no input. A number that it answers is the one with which the program ends;
anything else is a good end.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
import importlib
from importlib.util import find_spec
from pathlib import Path
from typing import NamedTuple

import yaml

ROOT = Path(__file__).resolve().parents[1]  # the folder that is read when no root is given, looked up at every call
SETTINGS = Path("warehouse/warehouse.yaml")
PROOFS = Path("ops/proof")


class Step(NamedTuple):
    """One line of a file with steps."""

    name: str
    run: str  # "<module>:<function>"
    file: str  # the file that names it, as a path from the repository
    after: str = ""
    when: str = ""
    at: str = ""


def steps(root: Path | None = None) -> dict[str, Step]:
    """Every step by name; files in the order of their paths, steps in the order of the file."""
    return {step.name: step for step in _all(root or ROOT)}


def faults(root: Path | None = None) -> list[str]:
    """What the configuration check refuses, for example "gold.publish: warehouse.publish has no function mian",
    "gold.publish: no module warehouse.publsh" and
    "gold.publish twice: warehouse/warehouse.yaml and warehouse/x/steps.yaml"."""
    found, first = [], dict[str, Step]()
    for step in _all(root or ROOT):
        known = first.setdefault(step.name, step)
        if known is not step:
            found.append(f"{step.name} twice: {known.file} and {step.file}")
        elif missing := _missing(step):
            found.append(f"{step.name}: {missing}")
    return found


def start(name: str, root: Path | None = None) -> int:
    """Runs the step and, when it ended well, `follow`. Answers the first number not 0."""
    module, _, function = steps(root)[name].run.partition(":")
    answer = getattr(importlib.import_module(module), function)()
    # Some functions answer what they wrote, such as warehouse.publish.main; that is a good end.
    return (int(answer) if isinstance(answer, int) else 0) or follow(name, root)


def follow(name: str, root: Path | None = None) -> int:
    """Runs every step with "after: <name>", in their order; one that ends badly does not stop the next. Answers the
    first number not 0. run.py calls it after a step that it still starts itself (silver_gold.build, gold.facts)."""
    answers = [start(step.name, root) for step in steps(root).values() if step.after == name]
    return next((answer for answer in answers if answer), 0)


def _all(root: Path) -> Iterator[Step]:
    """Every step of every file, also a name that comes twice."""
    others = (path.relative_to(root) for path in root.rglob("steps.yaml"))
    files = [path for path in others if not path.is_relative_to(PROOFS) and not _left_out(path)]
    for file in sorted([SETTINGS, *files]):
        content = yaml.safe_load((root / file).read_text(encoding="utf-8")) or {}
        named = content.get("steps", {}) if file == SETTINGS else content
        for name, line in named.items():
            yield Step(name, file=file.as_posix(), **(line if isinstance(line, dict) else {"run": line}))


def _left_out(path: Path) -> bool:
    """Folders that begin with a point, and the packages of the portal."""
    return any(part.startswith(".") or part == "node_modules" for part in path.parts)


def _missing(step: Step) -> str:
    """What the step names and is not there. The module is only read, because the check has not every package."""
    module, _, function = step.run.partition(":")
    try:
        spec = find_spec(module)
    except ModuleNotFoundError:
        spec = None
    if spec is None or not spec.origin:
        return f"no module {module}"
    names: set[str] = set()
    for node in ast.parse(Path(spec.origin).read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.Assign):
            names |= {target.id for target in node.targets if isinstance(target, ast.Name)}
    return "" if function in names else f"{module} has no function {function}"
