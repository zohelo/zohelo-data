"""Scenario check of OPER-013: a list of the parts that are older than 12 months.

Written by the architect before the code. Settled here for the coder:

- ops/runs/steps.yaml: "runs.parts_age: {run: ops.runs.parts_age:main, when: weekly}". ops/runs/parts_age.py: ROOT (the
  folder of the repository, looked up at every call) and `main(today="")`, "YYYY-MM-DD", else the day of the clock.
- The parts are the lines of requirements.in, the versions in use those of requirements.txt. The day of a version is the
  earliest "upload_time_iso_8601" of its files in https://pypi.org/pypi/<name>/json, "releases". Whole months are
  counted; a part is on the list from 13 on ("listed: 14 months old"), whether or not a newer version exists.
- The reason stands on the line of the part in requirements.in: "# old on purpose: <why>". The line of xlrd gets one
  with this issue: 2.0.2 is from June 2025 and the newest. "# old on purpose:" without words is no reason.
- The list stands in the job summary and the annotation "parts of others". The alert (ops/alerts/cause.py) has the cause
  "parts:old" and is closed when the list is empty. When PyPI does not answer for a part, the others are still looked
  at, a warning names it, no alert is closed and the step ends 1.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from pathlib import Path
import re
import tempfile
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.stand_in import stand_in

PROVES = ["ops/runs/parts_age.py", "ops/runs/steps.yaml", "requirements.in"]
WHY = "  # old on purpose: no newer version exists"


def look(wanted: str, *, silent: str = "", summary: bool = False, **released: str) -> str:
    """The step on 2026-12-27 with this requirements.in; `released`: the day of the version 2.0.1 of each part."""
    alerts: list[str] = []
    closed: list[str] = []

    def raise_alert(cause: str, what: str, since: str, affected: str, to_do: str, *who: str, **more: str) -> None:
        alerts.append(cause)

    names = [name.replace("_", "-") for name in released]
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, GitHub() as pypi:
        root = Path(folder)
        (root / "requirements.in").write_text(f"# Parts of others.\n{wanted}\n")
        locked = "".join(
            f"{name}==2.0.1 \\\n    --hash=sha256:{'0' * 64}\n    # via -r requirements.in\n" for name in names
        )
        (root / "requirements.txt").write_text(
            f"{locked}six==1.0.0 \\\n    --hash=sha256:{'1' * 64}\n    # via pandas\n"
        )
        for name, day in zip(names, released.values(), strict=True):
            files = [{"upload_time_iso_8601": f"{when}T10:00:00.000000Z"} for when in ("2026-12-01", day)]
            newer = [{"upload_time_iso_8601": "2026-12-20T10:00:00.000000Z"}]
            pypi.answers[f"GET https://pypi.org/pypi/{name}/json"] = (
                503
                if name == silent
                else {"info": {"version": "3.0"}, "releases": {"2.0.1": files, "3.0": newer, "1.0": []}}
            )
        with (
            stand_in(
                "ops.alerts.cause", raise_alert=raise_alert, close_alert=lambda cause, run="": closed.append(cause)
            ),
            mock.patch("time.sleep"),
            mock.patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(root / "summary.md")}),
            redirect_stdout(printed),
        ):
            module = importlib.import_module("ops.runs.parts_age")
            with mock.patch.object(module, "ROOT", root):
                code = module.main("2026-12-27")
        text = (root / "summary.md").read_text() if (root / "summary.md").exists() else ""
    said = text if summary else printed.getvalue()
    found = [
        f"{name} listed: {age} months old"
        for name in names
        for age in re.findall(rf"\b{name}\b[^\n]*?listed: (\d+) months old", said)[:1]
    ]
    warned = f", warned about {silent}" if silent and silent in printed.getvalue() else ""
    text = f"{'; '.join(found) or 'not listed'}, {len(alerts)} alert {sorted(set(alerts))}"
    return f"{text}, closed {closed}, ends {code}{warned}"


def step() -> str:
    """The line of the step."""
    line = yaml.safe_load(Path("ops/runs/steps.yaml").read_text())["runs.parts_age"]
    return f"{line['run']} {line['when']}"


def reason() -> str:
    """The reason beside xlrd."""
    line = next(line for line in Path("requirements.in").read_text().splitlines() if line.startswith("xlrd"))
    return "has a reason" if re.search(r"# .*old on purpose: \w+", line) else "no reason"


def main() -> int:
    """All scenarios of OPER-013."""
    cases = Cases()
    old = "1 alert ['parts:old'], closed [], ends 0"
    none = "not listed, 0 alert [], closed ['parts:old'], ends 0"
    for words, wanted, day, expected in (
        ("released 2025-10-01", "xlrd==2.0.1", "2025-10-01", f"xlrd listed: 14 months old, {old}"),
        ("without a version of ours", "xlrd", "2025-10-01", f"xlrd listed: 14 months old, {old}"),
        ("with a note", "xlrd>=1.5  # old Excel workbooks", "2025-10-01", f"xlrd listed: 14 months old, {old}"),
        ("13 months", "xlrd", "2025-11-27", f"xlrd listed: 13 months old, {old}"),
        ("a day less than 13 months", "xlrd", "2025-11-28", none),
        ("a new part", "xlrd", "2026-10-01", none),
    ):
        cases.same("S-OPER-013-1", words, found=lambda w=wanted, d=day: look(w, xlrd=d), expected=expected)
    cases.same("S-OPER-013-1", "the weekly step", found=step, expected="ops.runs.parts_age:main weekly")
    cases.same(
        "S-OPER-013-2",
        '"# old on purpose: no newer version exists"',
        found=lambda: look(f"xlrd==2.0.1{WHY}", xlrd="2025-10-01").split(",")[0],
        expected="not listed",
    )
    cases.same(
        "S-OPER-013-2",
        "after another note",
        found=lambda: look("xlrd  # old Excel workbooks; old on purpose: the newest", xlrd="2025-10-01"),
        expected=none,
    )
    cases.same(
        "S-OPER-013-2",
        "no words after it",
        found=lambda: look("xlrd  # old on purpose:", xlrd="2025-10-01"),
        expected=f"xlrd listed: 14 months old, {old}",
    )
    cases.same("S-OPER-013-2", "xlrd in requirements.in", found=reason, expected="has a reason")
    cases.same(
        "S-OPER-013-3",
        "1 part",
        found=lambda: look(f"xlrd\npandas{WHY}\nboto3", xlrd="2025-10-01", pandas="2025-01-01", boto3="2026-12-01"),
        expected=f"xlrd listed: 14 months old, {old}",
    )
    cases.same(
        "S-OPER-013-3",
        "3 parts in the summary, still 1 alert",
        found=lambda: look(
            "xlrd\npandas\ndbt-core", summary=True, xlrd="2025-10-01", pandas="2025-01-01", dbt_core="2024-12-27"
        ),
        expected=f"xlrd listed: 14 months old; pandas listed: 23 months old; dbt-core listed: 24 months old, {old}",
    )
    cases.same(
        "S-OPER-013-3",
        "PyPI does not answer for one",
        found=lambda: look("pandas\nxlrd", silent="pandas", xlrd="2026-10-01", pandas="2025-01-01"),
        expected="not listed, 0 alert [], closed [], ends 1, warned about pandas",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
