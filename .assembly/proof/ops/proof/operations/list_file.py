"""Scenario check of OPER-036: a corrected list in a file reaches its table.

Written by the architect before the code. A model names its list with `config(list_file='dimension_lists/x.csv')`, a
path from warehouse/, and reads it with `from {{ list_file() }}`: every column is text, an empty cell is null. A file
that is not there ends the build with "no file <name>", in the macro and in warehouse/changed.py, which reads the file
for the fingerprint of the model. The file is not part of the shared code: other models keep their fingerprint.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import importlib
import json
import time
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.models import ROOT, Models, once
from ops.proof.store import Store, environment

PROVES = ["warehouse/changed.py", "warehouse/macros/rules/operations/list_file.sql"]
LIST = "dimension_lists/activity.csv"
TEXT = "code,name_en,note\n01,Crops,\n02,Forestry,as named\nA,All,\n"
MODELS = {
    "gold/activity.sql": "{{ config(list_file='" + LIST + "') }}\nselect * from {{ list_file() }}",
    "gold/reader.sql": "select count(*) as lines from {{ ref('activity') }}",
    "gold/apart.sql": "select 1 as a",
}


@contextmanager
def of(project: Models) -> Iterator[Any]:
    """warehouse/changed.py, reading this project."""
    changed = importlib.import_module("warehouse.changed")
    env = {**environment(), "PYTHONPATH": str(ROOT)}
    with mock.patch.object(changed, "PROJECT", project.folder), mock.patch.object(changed, "dbt_env", lambda: env):
        yield changed


class Changed:
    """A build of three models, then the plans of the next builds: nothing changed, one line of the list changed."""

    def __init__(self, store: Store) -> None:
        from ingestion.common.r2 import catalog

        with Models(MODELS, files={LIST: TEXT}) as project, of(project) as changed:
            self._build(project, changed)
            self.first = store.rows("gold.activity")
            self.nothing = changed.plan(catalog(), changed.manifest())["select"]
            project.write(LIST, TEXT.replace("Forestry", "Forestry and logging"))
            plan = changed.plan(catalog(), changed.manifest())
            self.line, self.reasons = plan["select"], plan["reasons"]
            self._build(project, changed, *self.line)
            self.second = store.rows("gold.activity")
            self.after = changed.plan(catalog(), changed.manifest())["select"]

    @staticmethod
    def _build(project: Models, changed: Any, *names: str) -> None:
        from ingestion.common.r2 import catalog

        start = int(time.time() * 1000)
        project.build(*names)
        results = json.loads((project.folder / "target/run_results.json").read_text())["results"]
        changed.record(catalog(), changed.manifest(), results, start, [])


def missing(*, planned: bool) -> str:
    """The build of a model whose file does not exist: found by the plan, or by the macro."""
    model = {"gold/activity.sql": MODELS["gold/activity.sql"].replace("activity.csv", "activty.csv")}
    with Models(model, files={LIST: TEXT}) as project, of(project) as changed:
        if not planned:
            said = project.build(fails=True)
            return f"stopped: {'no file activty.csv' if 'no file activty.csv' in said else 'other words'}"
        try:
            changed.models(changed.manifest())
        except Exception as error:
            return f"stopped: {'no file activty.csv' if 'no file activty.csv' in str(error) else error}"
    return "not stopped"


def main() -> int:
    """All scenarios of OPER-036."""
    cases = Cases()
    with Store() as store:
        changed = once(lambda: Changed(store))
        cases.same(
            "S-OPER-036-1",
            "1 changed line",
            found=lambda: (
                "1 model and its readers"
                if sorted(changed().line) == ["activity", "reader"] and changed().reasons["activity"] == "code changed"
                else str(changed().reasons)
            ),
            expected="1 model and its readers",
        )
        cases.same(
            "S-OPER-036-1",
            "the table afterwards",
            found=lambda: f"{changed().second[1]['name_en']}, then {len(changed().after)} models",
            expected="Forestry and logging, then 0 models",
        )
        cases.same("S-OPER-036-2", "0 changes", found=lambda: f"{len(changed().nothing)} models", expected="0 models")
        cases.same(
            "S-OPER-036-3",
            "01",
            found=lambda: "01, not 1" if changed().first[0]["code"] == "01" else repr(changed().first[0]["code"]),
            expected="01, not 1",
        )
        cases.same(
            "S-OPER-036-3",
            "an empty cell",
            found=lambda: [row["note"] for row in changed().first],
            expected=[None, "as named", None],
        )
    with Store():
        for planned in (True, False):
            cases.same(
                "S-OPER-036-4",
                f"activty.csv, {'in the plan' if planned else 'in the macro'}",
                found=lambda planned=planned: missing(planned=planned),
                expected="stopped: no file activty.csv",
            )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
