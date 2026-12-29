"""Scenario check of OPER-031: the next steps go on after a failed table.

Written by the architect before the code. warehouse/build_parts/late_tables.py is described in
.assembly/agreed/warehouse/build_parts/late_tables.py. Settled here for the coder:

- warehouse/build.py updates the kept list at the end of every build: a table that was built leaves it, a table that
  failed or waits for a failed one enters it, any other stays as it was. A table that is late already keeps its first
  day in "since". The tables made from a failed one are read from "depends_on" of dbt's manifest, also those that this
  build did not choose. A failed data test makes every table late that it reads.
- The build then ends with 0 and a warning instead of an error, unless a shared list is late for an error of its own.
  dbt ending badly without any result, and a table with more than twice its limit of rows, still end it with 1.
- pipeline.yml is prepared and is not changed here: as soon as late_tables.py exists, gold.publish starts after a failed
  gold.facts too. A failed build still keeps both from starting, and so does a cancelled run, a cancelled build, a build
  that another run covers, and a plan without the step.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from functools import cache
import importlib
import io
import json
from pathlib import Path
import re
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.workflow import run, steps, workflow

PROVES = ["warehouse/build.py", "warehouse/build_parts/late_tables.py", ".github/workflows/pipeline.yml"]
ROOT = Path(__file__).resolve().parents[3]
STATE = "_control/state/late_tables.json"
# Each table with the tables it is made from; the file of a shared list has another name than its table.
MADE_FROM = {
    "silver.a": [],
    "silver.b": ["silver.a"],
    "silver.c": [],
    "gold.d": ["silver.b"],
    "gold.dim_geography": ["silver.c"],
    "gold.dim_unit": [],
    "gold.kpi": [],
}
TESTS = {"test.p.unique_c": ["silver.c"]}


def key(table: str) -> str:
    """The name of a table in the results of dbt."""
    name = table.split(".")[1]
    kind = "seed" if name == "kpi" else "model"
    return f"{kind}.p.{'poc_' if name.startswith('dim_') else ''}{name}"


def manifest() -> dict[str, Any]:
    """What dbt says about the tables."""
    nodes: dict[str, Any] = {}
    for table, parents in MADE_FROM.items():
        group, name = table.split(".")
        nodes[key(table)] = {
            "unique_id": key(table),
            "resource_type": key(table).split(".")[0],
            "schema": group,
            "name": key(table).split(".")[-1],
            "alias": name,
            "config": {},
            "database": "l",
            "depends_on": {"nodes": [key(parent) for parent in parents], "macros": []},
        }
    for test, parents in TESTS.items():
        nodes[test] = {
            "unique_id": test,
            "resource_type": "test",
            "schema": "tests",
            "name": test.split(".")[-1],
            "alias": test.split(".")[-1],
            "config": {},
            "depends_on": {"nodes": [key(parent) for parent in parents], "macros": []},
        }
    children: dict[str, list[str]] = {name: [] for name in nodes}
    for name, node in nodes.items():
        for parent in node["depends_on"]["nodes"]:
            children[parent].append(name)
    parents = {name: node["depends_on"]["nodes"] for name, node in nodes.items()}
    return {"nodes": nodes, "sources": {}, "metrics": {}, "exposures": {}, "child_map": children, "parent_map": parents}


class Platform:
    """The store with the kept list, and the builds that ran."""

    def __init__(self, **late: dict[str, str]) -> None:
        self.store = Memory({STATE: {name.replace("__", "."): entry for name, entry in late.items()}} if late else {})
        self.code = 0
        self.words = ""

    def build(self, *, crashed: bool = False, too_large: bool = False, **ends: str) -> Platform:
        """A build with these ends of its tables: a="error", b="skipped"; `unique_c` is a data test."""
        build = importlib.import_module("warehouse.build")
        names = {table.split(".")[1]: key(table) for table in MADE_FROM} | {"unique_c": "test.p.unique_c"}
        results = [
            {"unique_id": names[name], "status": end, "message": "area empty" if end in ("error", "fail") else "ok"}
            for name, end in ends.items()
        ]
        bad = crashed or any(end in ("error", "fail") for end in ends.values())
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, self.store, redirect_stdout(printed):
            (Path(folder) / "target").mkdir()
            (Path(folder) / "target" / "manifest.json").write_text(json.dumps(manifest()))
            with (
                stand_in("ops.steps", steps=lambda root=None: {}),  # the rules at the end of a build read the store
                mock.patch.object(build, "PROJECT", Path(folder)),
                mock.patch.object(build, "_dbt", return_value=(int(bad), results, "out of memory")),
                mock.patch.object(build, "row_ceilings", return_value={"above_twice": ["c"] if too_large else []}),
            ):
                self.code = build.main(" ".join(ends) or "a")
        lines = [line for line in printed.getvalue().splitlines() if "warehouse dbt build" in line]
        self.words = " ".join(sorted({line.split("]")[0].strip("[") for line in lines}))
        return self

    def late(self) -> dict[str, dict[str, str]]:
        """The kept list."""
        return dict(self.store.json(STATE)) if STATE in self.store.objects else {}

    def names(self) -> str:
        """The names in the file, those of silver in capital letters without their group."""
        names = [name.split(".")[1].upper() if name.startswith("silver.") else name for name in sorted(self.late())]
        return f"{STATE}: {', '.join(sorted(names, key=lambda name: (name.islower(), name)))}"

    def ended(self) -> str:
        """The end of the step and the kind of line it wrote."""
        return f"{'good' if self.code == 0 else 'failed'} with a {self.words}"


def reasons() -> str:
    """Why each table is late."""
    late = Platform().build(a="error", b="skipped", c="success").late()
    return "; ".join(f"{name} {entry['reason']}" for name, entry in sorted(late.items()))


def first_day() -> str:
    """The day of a table that was late before, and of one that is late since today."""
    late = Platform(silver__a={"reason": "own error", "since": "2026-12-01"}).build(a="error", c="error").late()
    return f"{late['silver.a']['since']}, {'today' if late['silver.c']['since'] > '2026-12-01' else 'the same'}"


def job(name: str) -> dict[str, Any]:
    """A job of pipeline.yml."""
    return dict(workflow("pipeline.yml")["jobs"][name])


@cache
def planned() -> dict[str, str]:
    """The outputs of the plan."""
    [step] = steps("pipeline.yml", "run.py plan")
    code, _, said = run(
        step, SOURCE="platform", RUN="x", FILTER="", MAX_ITEMS="0", PARALLEL_DOWNLOADS="4", PARALLEL_JOBS="1"
    )
    assert code == 0, "the plan broke off"
    return said


def starts(
    name: str, *, cancelled: bool = False, plan: tuple[str, ...] = (), decision: str = "build", **ends: str
) -> bool:
    """Does GitHub start this job after jobs that ended like this? Reads its line "if" the way GitHub does."""
    results = {"plan": "success", "build-queue": "success", "silver-gold-build": "success", "gold-facts": "success"}
    results |= {key_.replace("_", "-"): end for key_, end in ends.items()}
    needs = job(name)["needs"]
    needed = [needs] if isinstance(needs, str) else needs
    outputs = {
        "plan": {**planned(), "activities": json.dumps(plan or ("silver_gold.build", "gold.facts", "gold.publish"))},
        "build-queue": {"decision": decision},
    }
    # A job that is not reached counts for failure() only when it is before this one.
    before = {"gold-facts": ("plan", "build-queue", "silver-gold-build")}.get(name, tuple(results))
    failed = any(results[one] == "failure" for one in before if one in needed or one != "gold-facts")
    text = str(job(name).get("if", "success()")).strip().removeprefix("${{").removesuffix("}}").strip()
    if not re.search(r"\b(always|cancelled|failure|success)\(\)", text):
        text = f"success() && ({text})"

    def looked_up(found: re.Match[str]) -> str:
        one, field = found.group(1), found.group(2)
        assert one in needed, f"{name} asks for {one} and does not need it"
        return repr(results[one] if field == "result" else outputs.get(one, {}).get(field.split(".")[1], ""))

    text = re.sub(r"needs\.([\w-]+)\.(result|outputs\.\w+)", looked_up, text)
    text = text.replace("&&", " and ").replace("||", " or ")
    text = re.sub(r"!(?!=)", " not ", text)
    good = all(results[one] == "success" for one in needed) and not cancelled
    known = {
        "always": lambda: True,
        "cancelled": lambda: cancelled,
        "failure": lambda: failed and not cancelled,
        "success": lambda: good,
        "contains": lambda where, what: what in where,
        "fromJSON": json.loads,
    }
    return bool(eval(text, {"__builtins__": {}}, known))  # the line of our own workflow, with the names above only


def later(build_code: int) -> str:
    """The later steps that start after a build with this end."""
    end = "failure" if build_code else "success"
    facts = starts("gold-facts", silver_gold_build=end)
    publish = starts("gold-publish", silver_gold_build=end, gold_facts="success" if facts else "skipped")
    return f"{int(facts) + int(publish)} later steps"


def shared(name: str) -> str:
    """The build in which this shared list fails."""
    platform = Platform().build(c="success", **{name: "error"})
    return f"{'failed' if platform.code else 'good'}, {later(platform.code)}"


def publish_after(**ends: Any) -> str:
    """Does gold.publish start?"""
    return "gold.publish started" if starts("gold-publish", **ends) else "gold.publish not started"


def main() -> int:
    """All scenarios of OPER-031."""
    cases = Cases()
    cases.same(
        "S-OPER-031-1",
        "A fails",
        found=lambda: Platform().build(a="error", b="skipped", c="success").names(),
        expected="_control/state/late_tables.json: A, B, gold.d",
    )
    cases.same(
        "S-OPER-031-1",
        "without the table that nobody chose",
        found=lambda: ", ".join(
            name
            for name in Platform().build(a="error", b="skipped", c="success").names().split(": ")[1].split(", ")
            if name.isupper()
        ),
        expected="A, B",
    )
    cases.same(
        "S-OPER-031-1",
        "the end of the step",
        found=lambda: Platform().build(a="error", b="skipped", c="success").ended() + ", " + later(0),
        expected="good with a warning, 2 later steps",
    )
    cases.same(
        "S-OPER-031-1",
        "the reasons",
        found=reasons,
        expected="gold.d waits for silver.b; silver.a own error; silver.b waits for silver.a",
    )
    cases.same(
        "S-OPER-031-1",
        "a data test of C finds rows",
        found=lambda: (lambda p: f"{p.names()}, {p.ended()}")(Platform().build(c="success", unique_c="fail")),
        expected="_control/state/late_tables.json: C, gold.dim_geography, good with a warning",
    )
    cases.same("S-OPER-031-1", "late for days", found=first_day, expected="2026-12-01, today")
    cases.same(
        "S-OPER-031-2",
        "1 of 40 blocks failed",
        found=lambda: publish_after(gold_facts="failure"),
        expected="gold.publish started",
    )
    for words, ends in (
        ("the run was cancelled", {"cancelled": True}),
        ("a newer build took over", {"silver_gold_build": "cancelled", "gold_facts": "skipped"}),
        ("another run builds", {"decision": "covered", "silver_gold_build": "skipped", "gold_facts": "skipped"}),
        ("the loading of facts was cancelled", {"gold_facts": "cancelled"}),
        ("the build failed", {"silver_gold_build": "failure", "gold_facts": "skipped"}),
        ("the plan failed", {"plan_": "failure"}),
        ("not in the plan", {"plan": ("gold.facts",)}),
    ):
        given = dict(ends)
        if "plan_" in given:
            given = {"build_queue": "failure", "silver_gold_build": "skipped", "gold_facts": "skipped"}
        cases.same(
            "S-OPER-031-2",
            words,
            found=lambda given=given: publish_after(**given),
            expected="gold.publish not started",
        )
    cases.same(
        "S-OPER-031-2",
        "a run without facts",
        found=lambda: publish_after(gold_facts="skipped", plan=("gold.publish",), silver_gold_build="skipped"),
        expected="gold.publish started",
    )
    cases.same("S-OPER-031-3", "dim_geography", found=lambda: shared("dim_geography"), expected="failed, 0 later steps")
    cases.same("S-OPER-031-3", "dim_unit", found=lambda: shared("dim_unit"), expected="failed, 0 later steps")
    cases.same("S-OPER-031-3", "kpi", found=lambda: shared("kpi"), expected="failed, 0 later steps")
    cases.same(
        "S-OPER-031-3",
        "their names stand once",
        found=lambda: (lambda late: f"{late.stops(['silver.a', 'gold.dim_unit'])}, {late.stops(['silver.a'])}")(
            importlib.import_module("warehouse.build_parts.late_tables")
        ),
        expected="True, False",
    )
    cases.same(
        "S-OPER-031-3",
        "dbt breaks off, or a table is far too large",
        found=lambda: f"{Platform().build(crashed=True).code}, {Platform().build(too_large=True, c='success').code}",
        expected="1, 1",
    )
    late = {"reason": "own error", "since": "2026-12-01"}
    cases.same(
        "S-OPER-031-4",
        "A and B built",
        found=lambda: (
            "empty list"
            if (p := Platform(silver__a=late, silver__b=late).build(a="success", b="success")).late() == {}
            and STATE in p.store.objects
            else str(p.late())
        ),
        expected="empty list",
    )
    cases.same(
        "S-OPER-031-4",
        "only A built",
        found=lambda: Platform(silver__a=late, silver__b=late).build(a="success", c="success").names(),
        expected="_control/state/late_tables.json: B",
    )
    after = {"gold_facts": "failure", "gold_publish": "success", "plan": ("serving.refresh_index",)}
    cases.same(
        "S-OPER-031-2",
        "the index of what was published",
        found=lambda: f"started {starts('serving-refresh-index', **after)}",
        expected="started True",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
