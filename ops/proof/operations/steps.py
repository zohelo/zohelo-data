"""Scenario check of OPER-003: steps are found by name.

Written by the architect before the code. It uses ops/steps.py by the names of .assembly/agreed/ops/steps.py and run.py
by its command. What is settled here:

- warehouse/warehouse.yaml gets a part "steps" with gold.publish (warehouse.publish:main) and serving.refresh_index
  (portal.publish_index:main). silver_gold.build and gold.facts take the filter of the run, so run.py goes on starting
  them itself and calls ops.steps.follow after them.
- A file steps.yaml anywhere in the repository counts, except below ops/proof and in folders that begin with a point.
- `run.py activity --source platform --activity <step>` takes every step that a file names; being named there is its
  authorization. `run.py schedule --check` shows the texts of ops.steps.faults among its problems.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
import run

PROVES = ["run.py", "warehouse/warehouse.yaml", "ops/steps.py"]
PART = """
def note(name, answer=None):
    with open(__file__ + ".log", "a") as file:
        file.write(name + "\\n")
    return answer

def main(): return note("gold.publish")
def rows(): return note("gold.publish", {"files": 40})
def broken(): note("gold.publish"); raise RuntimeError("page 503")
def bad(): return note("gold.publish", 1)
def first(): return note("first")
def second(): return note("second")
def three(): return note("first", 3)
"""
AFTER = {
    "zz.first": {"run": "zz_part.keep:first", "after": "gold.publish"},
    "aa.second": {"run": "zz_part.keep:second", "after": "gold.publish"},
    "zz.other": {"run": "zz_part.keep:three", "after": "gold.facts"},
}


@contextmanager
def folder(platform: dict[str, Any], **files: dict[str, Any]) -> Iterator[Path]:
    """A repository of its own with these steps; ops.steps reads it for as long as the block runs."""
    module = importlib.import_module("ops.steps")
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        for path, steps in {"warehouse/warehouse.yaml": {"steps": platform}, **files}.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(json.dumps(steps))
        (root / "zz_part").mkdir(exist_ok=True)
        (root / "zz_part" / "keep.py").write_text(PART)
        with mock.patch.object(module, "ROOT", root), mock.patch.object(sys, "path", [name, *sys.path]):
            try:
                yield root
            finally:
                for known in [known for known in sys.modules if known.split(".")[0] == "zz_part"]:
                    del sys.modules[known]


def ran(root: Path) -> str:
    """What the functions of the part noted, in order."""
    log = root / "zz_part" / "keep.py.log"
    return ", ".join(log.read_text().split()) if log.exists() else "0 steps"


def pipeline(step: str) -> int | str:
    """The step started by the command of the pipeline."""
    printed = io.StringIO()
    with Memory(), redirect_stdout(printed), redirect_stderr(printed):
        try:
            return run.main(["activity", "--source", "platform", "--activity", step])
        except (RuntimeError, SystemExit) as fault:
            return f"{type(fault).__name__}: {fault} {printed.getvalue()[-300:]}"


def named(step: str) -> str:
    """The function that warehouse.yaml names for the step."""
    return str(importlib.import_module("ops.steps").steps()[step].run)


def by_name() -> str:
    """gold.publish is started as the settings of today say, not as run.py says."""
    from warehouse import publish

    if named("gold.publish") != "warehouse.publish:main":
        return named("gold.publish")
    alone = {"gold.publish": "warehouse.publish:main"}  # without the steps of today that wait for it
    with folder(alone), mock.patch.object(publish, "main", return_value=None) as main_:
        answer = pipeline("gold.publish")
    called = {0: "not called", 1: "called once"}.get(main_.call_count, f"called {main_.call_count} times")
    return f"warehouse.publish.main is {called}" + (f", {answer}" if answer else "")


def other_function() -> str:
    """The same step after the line in the settings was changed."""
    with folder({"gold.publish": "zz_part.keep:main"}) as root:
        return f"{pipeline('gold.publish')}: {ran(root)}"


def new_file() -> str:
    """A part adds a step with a file of its own."""
    files = {"warehouse/first_values/steps.yaml": {"gold.first_values": "zz_part.keep:first"}}
    with folder({"gold.publish": "zz_part.keep:main"}, **files) as root:
        file = importlib.import_module("ops.steps").steps()["gold.first_values"].file
        return f"step found in {file}" if pipeline("gold.first_values") == 0 and ran(root) == "first" else "not started"


def order() -> str:
    """The steps of three files; one below ops/proof does not count."""
    files = {
        "zz_part/steps.yaml": {"z.one": "zz_part.keep:first", "a.two": "zz_part.keep:second"},
        "ops/runs/steps.yaml": {"m.three": {"run": "zz_part.keep:first", "when": "daily"}},
        "ops/proof/samples/steps.yaml": {"p.four": "zz_part.keep:first"},
    }
    with folder({"gold.publish": "zz_part.keep:main"}, **files):
        found = importlib.import_module("ops.steps").steps()
        return ", ".join(f"{step.name}{' ' * bool(step.when)}{step.when}" for step in found.values())


def refused(platform: dict[str, Any], **files: dict[str, Any]) -> str:
    """The faults, as the configuration check prints them."""
    with folder(platform, **files):
        printed = io.StringIO()
        with redirect_stdout(printed):
            code = run.main(["schedule", "--check"])
        faults = importlib.import_module("ops.steps").faults()
        problems = json.loads(printed.getvalue().splitlines()[-1])["problems"]
    return "; ".join(faults) if code == 1 and set(faults) <= set(problems) else f"{code}: {faults}, {problems}"


def twice() -> str:
    """The same name in two files."""
    text = refused(
        {"gold.publish": "zz_part.keep:main"}, **{"warehouse/x/steps.yaml": {"gold.publish": "zz_part.keep:main"}}
    )
    start = "gold.publish twice: "
    return f"refused: {text.removeprefix(start)}" if text.startswith(start) else text


def nothing_refused() -> str:
    """The settings of today."""
    module = importlib.import_module("ops.steps")
    return f"{len(module.faults())} faults, {named('serving.refresh_index')}"


def imports() -> str:
    """The import lines of run.py that name a part."""
    names: list[str] = []
    for node in ast.walk(ast.parse(Path(run.__file__).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    parts = ("warehouse.publish", "warehouse.catalog", "portal")
    found = [name for name in names if name.startswith(parts)]
    return f"{len(found)} matches"


def after(function: str) -> str:
    """gold.publish with two steps that wait for it; `function` is what it runs."""
    with folder({"gold.publish": f"zz_part.keep:{function}"}, **{"warehouse/x/steps.yaml": AFTER}) as root:
        answer = pipeline("gold.publish")
        return f"{ran(root)}{'' if answer == 0 else ', ended badly'}"


def one_fails() -> str:
    """The first of the two that wait answers 3."""
    steps = {**AFTER, "zz.first": {"run": "zz_part.keep:three", "after": "gold.publish"}}
    with folder({"gold.publish": "zz_part.keep:main"}, **{"warehouse/x/steps.yaml": steps}) as root:
        return f"{ran(root)} before, {pipeline('gold.publish')}: {ran(root)}"


def after_build() -> str:
    """A step that waits for one that run.py starts itself."""
    from warehouse import facts

    steps = {"zz.first": {"run": "zz_part.keep:first", "after": "gold.facts"}}
    with (
        folder({"gold.publish": "zz_part.keep:main"}, **{"warehouse/x/steps.yaml": steps}) as root,
        mock.patch.object(facts, "activity", return_value=0) as activity,
    ):
        return f"{pipeline('gold.facts')}: {activity.call_count} time, then {ran(root)}"


def main() -> int:
    """All scenarios of OPER-003."""
    cases = Cases()
    cases.same("S-OPER-003-1", "gold.publish", found=by_name, expected="warehouse.publish.main is called once")
    cases.same("S-OPER-003-1", "another function in the settings", found=other_function, expected="0: gold.publish")
    cases.same(
        "S-OPER-003-2", "new steps.yaml", found=new_file, expected="step found in warehouse/first_values/steps.yaml"
    )
    cases.same(
        "S-OPER-003-2", "the steps in their order", found=order, expected="m.three daily, gold.publish, z.one, a.two"
    )
    cases.same(
        "S-OPER-003-3",
        "a function that does not exist",
        found=lambda: refused({"gold.publish": "warehouse.publish:mian"}),
        expected="gold.publish: warehouse.publish has no function mian",
    )
    cases.same(
        "S-OPER-003-3",
        "a module that does not exist",
        found=lambda: refused({"gold.publish": "zz_part.kep:main"}),
        expected="gold.publish: no module zz_part.kep",
    )
    cases.same(
        "S-OPER-003-3",
        "nothing is refused today",
        found=nothing_refused,
        expected="0 faults, portal.publish_index:main",
    )
    cases.same(
        "S-OPER-003-4",
        "gold.publish twice",
        found=twice,
        expected="refused: warehouse/warehouse.yaml and warehouse/x/steps.yaml",
    )
    cases.same("S-OPER-003-5", "import lines", found=imports, expected="0 matches")
    cases.same("S-OPER-003-6", "two wait", found=lambda: after("main"), expected="gold.publish, first, second")
    cases.same(
        "S-OPER-003-6",
        "gold.publish answers what it wrote, as today",
        found=lambda: after("rows"),
        expected="gold.publish, first, second",
    )
    for function, words in (("bad", "ends with 1"), ("broken", "breaks off")):
        cases.same(
            "S-OPER-003-6",
            f"gold.publish failed: it {words}",
            found=lambda function=function: waiting(function),
            expected="0 steps",
        )
    cases.same(
        "S-OPER-003-6",
        "the first one fails",
        found=one_fails,
        expected="0 steps before, 3: gold.publish, first, second",
    )
    cases.same("S-OPER-003-6", "after gold.facts", found=after_build, expected="0: 1 time, then first")
    return cases.end()


def waiting(function: str) -> str:
    """How many of the steps that wait ran after gold.publish ended badly."""
    text = after(function)
    return "0 steps" if text == "gold.publish, ended badly" else text


if __name__ == "__main__":
    raise SystemExit(main())
