"""Scenario check of PUBL-008: a version of the form lives 90 days after the notice.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/versions.py: copy
that file as it stands and fill in its functions. What is settled here:

- warehouse/published/versions.yaml is finished. The schemas of v1 are the files warehouse/published/schemas/
  *.schema.json, those of any other version stand in the folder with its name.
- check_pull_request(root, today) compares with the merge base of HEAD and origin/<GITHUB_BASE_REF, or main>, read with
  git (git merge-base, git ls-tree, git show). Its texts:
      v3/kpi.schema.json: sources.credit_pl is gone, a new version is needed
      v3/kpi.schema.json is gone, a new version is needed
      v1 is refused: 17 days left          (it left versions.yaml, and end(notice) is 17 days after today)
      v1 is refused: no notice
  A field is a name under "properties" at any depth, also inside "items"; the names of its parents stand before it with
  dots. A version that may go takes its schemas with it: no text about them. Without a base there is no text.
- publish.versions: {run: "warehouse.publish_parts.versions:main", after: gold.publish} stands before the line of
set.py.
- main() adds the field "ends" with the last day to every .json file with an object under 06_published/<version>/ of a
  version with a notice, and leaves all else as it is. The files of v3 have names made from their content and are left
  alone. In every run it writes "versions.json" with set.part("versions"):
      {"version": 3, "versions": {"v1": {"notice": "2027-01-01", "ends": "2027-04-01"}, "v2": {}, "v3": {}}}
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
import importlib
import json
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.parts import step
from ops.proof.publishing import Publishing, rules, value

PROVES = [
    "warehouse/publish_parts/versions.py",
    "warehouse/publish_parts/steps.yaml",
    "warehouse/published/versions.yaml",
]
ROOT = Path(__file__).resolve().parents[3]
STEPS = "warehouse/publish_parts/steps.yaml"
LIST, SCHEMAS = "warehouse/published/versions.yaml", "warehouse/published/schemas"
KPI = f"{SCHEMAS}/v3/kpi.schema.json"
VALUES = [value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 3.1)]
NOTICE = {"v1": {"notice": date(2027, 1, 1)}, "v2": {}, "v3": {}}
TOLD = {"version": 3, "versions": {"v1": {"notice": "2027-01-01", "ends": "2027-04-01"}, "v2": {}, "v3": {}}}


def program() -> Any:
    """The program of this issue."""
    return importlib.import_module("warehouse.publish_parts.versions")


def schema(*fields: str) -> dict[str, Any]:
    """A schema with these fields, and a list whose entries have them too."""
    held = {name: {"type": "string"} for name in fields}
    entries = {"type": "array", "items": {"type": "object", "properties": dict(held)}}
    return {"type": "object", "properties": {**held, "sources": entries}}


def files(versions: dict[str, Any] = NOTICE) -> dict[str, Any]:
    """The files of the base branch."""
    return {
        LIST: versions,
        KPI: schema("kpi", "unit"),
        f"{SCHEMAS}/v2/latest.schema.json": schema("value"),
        f"{SCHEMAS}/status.schema.json": schema("state"),
    }


def refused(change: Callable[[dict[str, Any]], Any], today: date = date(2027, 3, 15), **more: Any) -> list[str]:
    """What the check says about a pull request with this change."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)

        def git(*words: str) -> None:
            who = ("-c", "user.name=proof", "-c", "user.email=proof@example.org", "-c", "commit.gpgsign=false")
            subprocess.run(["git", *who, *words], cwd=root, check=True, capture_output=True)

        def write(held: dict[str, Any]) -> None:
            for name in {path.relative_to(root).as_posix() for path in root.glob("warehouse/**/*.*")} - set(held):
                (root / name).unlink()
            for name, body in held.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                text = yaml.safe_dump(body) if name.endswith("yaml") else json.dumps(body)
                (root / name).write_text(text, encoding="utf-8")
            git("add", "-A")
            git("commit", "-q", "--allow-empty", "-m", "a change")

        git("init", "-q", "-b", "work")
        held = files(**more)
        write(held)
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        change(held)
        write(held)
        with mock.patch.dict("os.environ", {"GITHUB_BASE_REF": "main"}):
            return list(program().check_pull_request(root, today))


def word(texts: list[str]) -> str:
    """The short answer."""
    return "refused" if texts else "passes"


def new_field(held: dict[str, Any]) -> None:
    """Adds a field and a file."""
    held[KPI] = schema("kpi", "unit", "note")
    held[f"{SCHEMAS}/v3/new.schema.json"] = schema("a")


def no_unit(held: dict[str, Any]) -> None:
    """Takes a field away, at the top and in the list."""
    held[KPI] = schema("kpi")


def new_name(held: dict[str, Any]) -> None:
    """Gives a field of the first form another name."""
    held[f"{SCHEMAS}/status.schema.json"] = schema("condition")


def no_file(held: dict[str, Any]) -> None:
    """Takes a whole schema away."""
    del held[f"{SCHEMAS}/v2/latest.schema.json"]


def without(version: str) -> Callable[[dict[str, Any]], None]:
    """Takes a version away with its schemas."""

    def change(held: dict[str, Any]) -> None:
        held[LIST] = {name: row for name, row in held[LIST].items() if name != version}
        for name in [name for name in held if name.startswith(SCHEMAS)]:
            if (name.split("/")[3] if name.count("/") == 4 else "v1") == version:
                del held[name]

    return change


def said(texts: list[str]) -> str:
    """The text without the name of the version."""
    return "; ".join(text.replace("v1 is ", "") for text in texts)


def in_run(proof: Callable[[Publishing], Any], versions: dict[str, Any] | None = None) -> Any:
    """A whole publishing run with this list of versions."""
    with tempfile.TemporaryDirectory() as folder, rules(), Publishing(VALUES) as run:
        path = Path(folder) / "versions.yaml"
        path.write_text(yaml.safe_dump(versions or NOTICE), encoding="utf-8")
        with mock.patch.object(program(), "FILE", path):
            ended = run.start()
        return f"ended with {ended}" if ended else proof(run)


def ends(run: Publishing) -> list[Any]:
    """The last day in the files of v1; whether the other files and other fields stayed as they were."""
    first = [key for key in run.keys("06_published/v1/") if key.endswith(".json")]
    days = {json.dumps(run.json(key).get("ends")) for key in first}
    others = [key for key in run.keys("06_published/v2/") + run.keys("06_published/v3/") if key.endswith(".json")]
    wrong = [key for key in others if "ends" in run.json(key)]
    status = run.json("06_published/v1/status.json")
    whole = len(first) > 3 and status["version"] == 1 and len(status["sources"]) > 100
    return [f'"ends": {day}' for day in sorted(days)] + wrong + ([] if whole else ["the files are not whole"])


def in_set(run: Publishing) -> str:
    """The file of this step in the list of the set."""
    if run.v3("versions.json") != TOLD:
        return f"versions.json is {run.v3('versions.json')}"
    return run.in_set("versions.json").replace("named in v3/set.json", "found in the set")


def quiet(run: Publishing) -> list[Any]:
    """With the list of today no file has a last day."""
    marked = [key for key in run.keys("06_published/") if key.endswith(".json") and "ends" in run.json(key)]
    return [marked, run.v3("versions.json")]


def finished() -> dict[str, Any]:
    """The list in the repository."""
    return dict(yaml.safe_load((ROOT / LIST).read_text(encoding="utf-8")))


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three, four, five, six = (f"S-PUBL-008-{number}" for number in range(1, 7))
    cases.same(one, "new field", found=lambda: word(refused(new_field)), expected="passes")
    cases.same(two, "field removed", found=lambda: word(refused(no_unit)), expected="refused")
    cases.same(
        two,
        "the texts",
        found=lambda: sorted(refused(no_unit) + refused(new_name) + refused(no_file)),
        expected=[
            "status.schema.json: sources.state is gone, a new version is needed",
            "status.schema.json: state is gone, a new version is needed",
            "v2/latest.schema.json is gone, a new version is needed",
            "v3/kpi.schema.json: sources.unit is gone, a new version is needed",
            "v3/kpi.schema.json: unit is gone, a new version is needed",
        ],
    )
    cases.same(three, "73 days", found=lambda: said(refused(without("v1"))), expected="refused: 17 days left")
    last = {"the last day but one": (date(2027, 3, 31), "refused: 1 days left"), "1 April": (date(2027, 4, 1), "")}
    for words, (day, expected) in last.items():
        cases.same(three, words, found=lambda day=day: said(refused(without("v1"), day)), expected=expected)
    cases.same(three, "no notice", found=lambda: refused(without("v2")), expected=["v2 is refused: no notice"])
    cases.same(three, "90 days", found=lambda: program().end(date(2027, 1, 1)), expected=date(2027, 4, 1))
    cases.same(four, "v1", found=lambda: in_run(ends), expected=['"ends": "2027-04-01"'])
    today: dict[str, Any] = {"v1": {}, "v2": {}, "v3": {}}
    cases.same(
        four,
        "no version ends",
        found=lambda: in_run(quiet, today),
        expected=[[], {"version": 3, "versions": today}],
    )
    cases.same(five, "1 run", found=lambda: in_run(in_set), expected="found in the set")
    cases.same(five, "the list of today", found=finished, expected=today)
    cases.same(
        six,
        "gold.publish",
        found=lambda: in_run(lambda run: run.in_set("versions.json")),
        expected="named in v3/set.json",
    )
    cases.same(
        six,
        "the line of the step",
        found=lambda: step(STEPS, "publish.versions"),
        expected="warehouse.publish_parts.versions:main, after: gold.publish",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
