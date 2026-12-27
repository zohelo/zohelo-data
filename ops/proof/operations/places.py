"""Scenario check of OPER-014: the build asks the parts by name.

Written by the architect before the code. It uses warehouse/build_parts/places.py by the names of
.assembly/agreed/warehouse/build_parts/places.py and starts warehouse/build.py with a stand-in for dbt. What is settled:

- places.py finds the functions with ops.steps.steps(root): the steps with `at: <place>`. They are given the inputs of
  the place and are never started as steps of the pipeline.
- build.py calls before_plan before it asks what has changed, table_failed once for every table that ended with an
  error, and end once, after the last try of dbt, also when a table failed. The name of a table is "<group>.<table>",
  read from target/manifest.json in the folder build.PROJECT ("schema" and "alias" of the node). Tests are no tables.
- A function at table_failed or end that breaks off is shown as a warning that names it; the build goes on and ends as
  it would have ended.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from contextlib import contextmanager, redirect_stdout
import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/build.py", "warehouse/build_parts/__init__.py", "warehouse/build_parts/places.py"]
ROOT = Path(__file__).resolve().parents[3]
PART = """
heard = []
def note(name):
    def function(*given):
        heard.append((name, *given))
        return answers.get(name)
    return function
answers = {}
a, b, c = note("a"), note("b"), note("c")
def breaks(*given): raise RuntimeError("no memory")
"""


@contextmanager
def parts(**at: str) -> Iterator[Any]:
    """Functions registered as `name="<place>"` or `name="<place>:<function>"`; gives the part that hears them."""
    named = {}
    for name, place in reversed(at.items()):
        where, _, function = place.partition(":")
        fields = {"name": name, "run": f"zz_part.hear:{function or name}", "file": "zz_part/steps.yaml"}
        named[name] = SimpleNamespace(**fields, after="", when="", at=where)
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "zz_part").mkdir()
        (Path(folder) / "zz_part" / "hear.py").write_text(PART)
        with (
            mock.patch.object(sys, "path", [folder, *sys.path]),
            stand_in("ops.steps", steps=lambda root=None: dict(named)),
        ):
            try:
                yield importlib.import_module("zz_part.hear")
            finally:
                for known in [known for known in sys.modules if known.split(".")[0] == "zz_part"]:
                    del sys.modules[known]


def places() -> Any:
    """The program under proof."""
    return importlib.import_module("warehouse.build_parts.places")


def built(*tries: dict[str, str], only_changed: bool = False) -> str:
    """A build of the tables silver.x, gold.dim_y (file poc_y) and the list gold.licence. Each try of dbt gives the
    ends it wrote; gives the end of the build and what was printed."""
    build = importlib.import_module("warehouse.build")
    names = {"model.p.x": ("silver", "x"), "model.p.poc_y": ("gold", "dim_y"), "seed.p.licence": ("gold", "licence")}
    nodes = {
        key: {
            "unique_id": key,
            "schema": group,
            "alias": name,
            "name": key.split(".")[-1],
            "config": {},
            "database": "l",
        }
        for key, (group, name) in names.items()
    }
    text = "HTTP 429" if len(tries) > 1 else "area empty"
    answers = []
    for ends in tries:
        rows = [
            {"unique_id": k, "status": s, "message": text if s in ("error", "fail") else "ok"} for k, s in ends.items()
        ]
        answers.append((int(any(s in ("error", "fail") for s in ends.values())), rows, ""))
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, Memory() as store, redirect_stdout(printed):
        (Path(folder) / "target").mkdir()
        manifest = {"nodes": nodes, "sources": {}, "metrics": {}, "child_map": {}, "parent_map": {}, "exposures": {}}
        (Path(folder) / "target" / "manifest.json").write_text(json.dumps(manifest))
        with (
            mock.patch.object(build, "PROJECT", Path(folder)),
            mock.patch.object(build, "_dbt", side_effect=answers),
            mock.patch.object(build, "row_ceilings", return_value={"above_twice": []}),
        ):
            code = build.main("" if only_changed else "x poc_y")
    files = [key for key in store.objects if "_portal_catalog" in key]
    warned = " with a warning" if any(line.startswith("[warning]") for line in printed.getvalue().splitlines()) else ""
    return f"ended {code}{warned}, {len(files)} files written under _portal_catalog"


def imports() -> str:
    """The import lines of build.py that name another part."""
    names: list[str] = []
    for node in ast.walk(ast.parse((ROOT / "warehouse" / "build.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return f"{sum(name.startswith(('warehouse.publish', 'warehouse.catalog')) for name in names)} matches"


def nothing_changed() -> str:
    """The build of what changed, when nothing did; the place before the plan is asked first."""
    with parts(a="before_plan", b="end") as part:
        changed = importlib.import_module("warehouse.changed")
        budget = importlib.import_module("ingestion.common.catalog_budget")
        plan = {"stalled": {}, "select": [], "reasons": {}, "unchanged": 3, "waiting": [], "empty_blocks": []}

        def planned(*_: Any) -> dict[str, Any]:
            part.heard.append(("plan",))
            return plan

        with (
            mock.patch.object(changed, "manifest", return_value={"nodes": {}}),
            mock.patch.object(changed, "plan", side_effect=planned),
            mock.patch.object(budget, "scheduled_build_open", return_value=True),
            mock.patch("ingestion.common.r2.catalog", return_value=None),
        ):
            return f"{built(only_changed=True)}; {part.heard}"


def failed(*tries: dict[str, str]) -> str:
    """What the function at the place table_failed is told."""
    with parts(a="table_failed") as part:
        built(*tries)
        told = [f"{table} ({error})" for _, table, error in part.heard]
    return f"called {'once' if len(told) == 1 else f'{len(told)} times'} with " + ", ".join(told)


def once_with_name() -> str:
    """The example of the issue: silver.x failed."""
    text = failed({"model.p.x": "error", "model.p.poc_y": "success", "test.p.unique_x": "fail"})
    return text.replace("silver.x (area empty)", "silver.x")


def second_try() -> str:
    """silver.x fails in the first try and is built in the second; dim_y fails in both."""
    first = {"model.p.x": "error", "model.p.poc_y": "error"}
    with mock.patch("time.sleep"):
        return failed(first, {"model.p.x": "success", "model.p.poc_y": "error"}, *[{"model.p.poc_y": "error"}] * 5)


def at_the_end() -> str:
    """What the function at the end is told."""
    with parts(a="end") as part:
        built({"model.p.x": "error", "model.p.poc_y": "skipped", "seed.p.licence": "success", "test.p.t": "pass"})
        return str([sorted(told.items()) for _, told in part.heard])


def broken() -> str:
    """A function that breaks off at the end of a good build."""
    with parts(a="end:breaks", b="end") as part:
        return f"{built({'model.p.x': 'success'})}; b heard {len(part.heard)}"


def order() -> str:
    """Two functions at one place, registered as b, then a."""
    with parts(b="table_failed", c="end", a="table_failed") as part:
        places().table_failed("silver.x", "page 503")
        names = [name for name, *_ in part.heard]
        listed = list(places().functions("table_failed").items())
    return ", then ".join(names) + f"; {listed}"


def asked(*given: Any, **answers: str) -> str:
    """The answer to a writer of blocks when the functions named here answer so."""
    with parts(**{name: "before_replace:a" if name == "row_rule" else "before_replace" for name in answers}) as part:
        part.answers.update({"a" if name == "row_rule" else name: text for name, text in answers.items()})
        good, why = places().before_replace("silver.x", Path("new.parquet"), [Path("one.parquet")])
        heard = {told for _, *told_ in part.heard for told in [str(told_)]}
    if heard != {"['silver.x', PosixPath('new.parquet'), [PosixPath('one.parquet')]]"} and answers:
        return f"told {heard}"
    return f"answer: {'yes' if good else 'no'}, {why.replace(': ', ', ', 1)}"


def breaks_off() -> str:
    """A function at before_replace that breaks off."""
    with parts(row_rule="before_replace:breaks"):
        return str(places().before_replace("silver.x", Path("new.parquet"), []))


def main() -> int:
    """All scenarios of OPER-014."""
    cases = Cases()
    good = {"model.p.x": "success"}
    clean = "0 files written under _portal_catalog"
    cases.same("S-OPER-014-1", "import lines", found=imports, expected="0 matches")
    cases.same("S-OPER-014-2", "a good build", found=lambda: heard_nothing(good), expected=f"ended 0, {clean}")
    cases.same(
        "S-OPER-014-2",
        "nothing has changed",
        found=nothing_changed,
        expected=f"ended 0, {clean}; [('a',), ('plan',), ('b', {{}})]",
    )
    cases.same("S-OPER-014-3", "silver.x failed", found=once_with_name, expected="called once with silver.x")
    cases.same(
        "S-OPER-014-3",
        "only what is failed after the last try",
        found=second_try,
        expected="called once with gold.dim_y (HTTP 429)",
    )
    cases.same(
        "S-OPER-014-3",
        "the end of the build",
        found=at_the_end,
        expected="[[('gold.dim_y', 'skipped'), ('gold.licence', 'built'), ('silver.x', 'failed')]]",
    )
    cases.same(
        "S-OPER-014-3", "a function breaks off", found=broken, expected=f"ended 0 with a warning, {clean}; b heard 1"
    )
    cases.same(
        "S-OPER-014-4",
        "a and b",
        found=order,
        expected="a, then b; [('a', 'zz_part.hear:a'), ('b', 'zz_part.hear:b')]",
    )
    cases.same(
        "S-OPER-014-5",
        "3 double rows",
        found=lambda: asked(c="yes", row_rule="no: 3 double rows"),
        expected="answer: no, row_rule, 3 double rows",
    )
    cases.same(
        "S-OPER-014-5",
        "all say yes, two with a note",
        found=lambda: asked(a="yes: 2 new codes", b="yes", c="yes: 1 row less"),
        expected="answer: yes, 2 new codes; 1 row less",
    )
    cases.same("S-OPER-014-5", "nobody is registered", found=asked, expected="answer: yes, ")
    cases.same("S-OPER-014-5", "a rule breaks off", found=breaks_off, expected="(False, 'row_rule failed: no memory')")
    return cases.end()


def heard_nothing(ends: dict[str, str]) -> str:
    """A build without a function at any place."""
    with parts():
        return built(ends)


if __name__ == "__main__":
    raise SystemExit(main())
