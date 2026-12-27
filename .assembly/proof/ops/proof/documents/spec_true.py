"""Scenario check of DOCS-007: the specification stays true.

Written by the architect before the code. Settled here for the coder, all in ops/checks/spec_true.py, with two steps in
ops/checks/steps.yaml: checks.requirement_asked (spec_true:pull_request, "when: a pull request") and checks.design_kept
(spec_true:week, weekly). ROOT is the folder of the repository, read at every call; FOLDER below lies in it.

`pull_request() -> int` answers 1 when it refuses. It reads the file GITHUB_EVENT_PATH (pull_request.body and
pull_request.head.ref) and BASE_REF; what changed is `git diff --name-only --no-renames origin/<BASE_REF>...HEAD`.
- It asks only when a program file changed: any file but *.md and those in docs, ops/proof and folders whose name begins
  with a dot. It does not ask about a branch that begins with "line/": the requirement was approved with that issue.
- Requirements: the numbers in the texts of the issues that the pull request closes ("Closes #12", as in
  ops/runs/linked_issue.py; read from GitHub with `requests` and GITHUB_TOKEN) that have an entry in 01_SRS.md. An entry
  begins with "- LOA-06 " and ends before the next empty line.
- Each is answered by the line "Requirement: LOA-06 unchanged" in the text of the pull request, or by a changed entry.
- One line each, printed and in the summary of the run (ingestion.common.report.step_summary):
      refused: LOA-06 unchanged or changed? Write "Requirement: LOA-06 unchanged" or change it in 01_SRS.md
      refused: LOA-06 is not changed in 01_SRS.md       for "Requirement: LOA-06 changed" and the same entry as before

`week() -> int` lists in the summary and answers 0. Two lines, with the names after a colon when there are any:
      1 without a part: ops/old.py
      1 built without a record: REG-04
- A program file (.py, .sql, .ts, .tsx, .js, .mjs) belongs to a part when design.json names it or a folder above it
  under "paths". Left out: ops/proof, folders named proof in portal, node_modules, dist, target and folders with a dot.
- A requirement with "Status: built" has a record when one of the numbers or files after the word "existing" in its line
  "Source:" stands in a file of .spec-engine/brownfield (a number) or is a file of the repository, or when an issue of
  03_BACKLOG.json with this requirement has a file of ops/proof that exists.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.github import HOME, GitHub

PROVES = ["ops/checks/spec_true.py", "ops/checks/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
FOLDER = ".spec-engine/changes/zohelo-data"
ENTRY = "- LOA-06 The rows of the last good version stay.\n  Status: new\n  Source: R-31, existing BR-09"
SRS = f"""# Requirements

{ENTRY}

- LOA-07 A refused file is set aside.
  Status: new
  Source: R-32

- REG-04 The state of a source is worked out by a script.
  Status: built
  Source: issue #3709, existing SD-REG-07, existing SD-LIN-01
"""
DESIGN = {"modules": [{"name": "Loading", "paths": ["ingestion", "ops/checks", "portal/app/src/a.ts"]}]}
FILES = {
    f"{FOLDER}/01_SRS.md": SRS,
    f"{FOLDER}/design.json": json.dumps(DESIGN),
    f"{FOLDER}/03_BACKLOG.json": json.dumps({"tickets": []}),
    "ingestion/refused.py": "KEEP = True\n",
    "docs/landing.md": "# Landing\n",
}
WORK = {"ingestion/refused.py": "KEEP = False\n"}
ASKED = "LOA-06 unchanged or changed?"


def write(root: Path, files: dict[str, str]) -> None:
    """Writes files into a folder."""
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def git(root: Path, *command: str) -> None:
    """A command of Git in a folder."""
    name = ["-c", "user.name=proof", "-c", "user.email=proof@example.org"]
    subprocess.run(["git", *name, *command], cwd=root, check=True, capture_output=True)


def started(root: Path, function: str, event: dict[str, Any] | None = None) -> tuple[Any, str]:
    """The answer of a step and the summary it wrote, for this folder."""
    module = importlib.import_module("ops.checks.spec_true")
    (root / "EVENT").write_text(json.dumps(event or {}))
    summary, printed = root / "SUMMARY", io.StringIO()
    names = {"GITHUB_EVENT_PATH": str(root / "EVENT"), "GITHUB_STEP_SUMMARY": str(summary), "BASE_REF": "main"}
    github = GitHub()
    for number, text in {
        12: "The file is set aside.\n\n## Requirements\n- LOA-06\n",
        13: "Uses UTF-8, WCAG-22.",
    }.items():
        github.answers[f"GET {HOME}/issues/{number}"] = {"number": number, "state": "open", "body": text}
    with (
        github,
        mock.patch.object(module, "ROOT", root),
        mock.patch.dict(os.environ, names),
        redirect_stdout(printed),
        redirect_stderr(printed),
    ):
        code = getattr(module, function)()
    text = summary.read_text(encoding="utf-8") if summary.exists() else ""
    if any(line and line not in printed.getvalue() for line in text.splitlines()):
        text += "\nnot printed"
    return code, text.strip()


def pull_request(body: str, change: dict[str, str], branch: str = "fix/12-refused") -> str:
    """The answer to a pull request that makes this change."""
    with tempfile.TemporaryDirectory() as home:
        root = Path(home)
        write(root, FILES)
        git(root, "init", "-q", "-b", "work")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "main")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        write(root, change)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "change")
        event = {"pull_request": {"number": 40, "body": body, "head": {"ref": branch}, "user": {"login": "somebody"}}}
        code, text = started(root, "pull_request", event)
    if not code:
        return "passes" if "refused" not in text else f"passes with {text}"
    return text


def asked(body: str = "Closes #12", change: dict[str, str] | None = None, branch: str = "fix/12-refused") -> str:
    """The same, up to the question mark or the end of the first sentence."""
    text = pull_request(body, WORK if change is None else change, branch)
    return text.partition("?")[0] + "?" if "?" in text else text


def changed(entry: str) -> dict[str, str]:
    """The program and the entry of the requirement change together."""
    return {**WORK, f"{FOLDER}/01_SRS.md": SRS.replace(ENTRY, entry)}


def week(files: dict[str, str]) -> list[str]:
    """The lines of the weekly list, for the small repository with these files too."""
    with tempfile.TemporaryDirectory() as home:
        root = Path(home)
        write(root, {**FILES, **files})
        git(root, "init", "-q")
        git(root, "add", "-A")
        code, text = started(root, "week")
    return [line for line in text.splitlines() if line] + ([f"answers {code}"] if code else [])


def ticket(proof: str) -> str:
    """A backlog with one issue for REG-04 whose proof is this file."""
    one = {
        "ticket_id": "SRC-001",
        "requirements": ["REG-04"],
        "target_files": ["ops/x.py", proof],
        "new_files": [proof],
    }
    return json.dumps({"releases": [{"tickets": [one]}]})


def main() -> int:
    """All scenarios of DOCS-007."""
    cases = Cases()
    first, second, third = "S-DOCS-007-1", "S-DOCS-007-2", "S-DOCS-007-3"
    cases.same(first, 'no line "Requirement: ..."', found=asked, expected=f"refused: {ASKED}")
    said = "Closes #12\n\nRequirement: LOA-06 unchanged\n"
    cases.same(first, "the pull request says so", found=lambda: asked(said), expected="passes")
    entry = ENTRY.replace("last good", "newest good")
    cases.same(first, "the requirement changes too", found=lambda: asked(change=changed(entry)), expected="passes")
    other = {**WORK, f"{FOLDER}/01_SRS.md": SRS.replace("set aside", "put aside")}
    cases.same(first, "another one changes", found=lambda: asked(change=other), expected=f"refused: {ASKED}")
    cases.same(
        first,
        "it says changed and nothing changed",
        found=lambda: asked(said.replace("unchanged", "changed")),
        expected="refused: LOA-06 is not changed in 01_SRS.md",
    )
    documents = {"docs/landing.md": "# Files\n", "ops/proof/loading/x.py": "A = 1\n", "ingestion/README.md": "# A\n"}
    cases.same(first, "only documents and proofs", found=lambda: asked(change=documents), expected="passes")
    cases.same(first, "an issue without a requirement", found=lambda: asked("Closes #13"), expected="passes")
    cases.same(first, "the assembly line", found=lambda: asked(branch="line/group-1-2"), expected="passes")
    old = {"ops/old.py": "A = 1\n"}
    record = {".spec-engine/brownfield/source.md": "SD-REG-07: worked out by ops/source_status.py\n"}
    cases.same(second, "ops/old.py", found=lambda: week({**old, **record})[0], expected="1 without a part: ops/old.py")
    fine = {
        "ingestion/a/b.py": "A = 1\n",
        "ops/checks/spec_true.py": "A = 1\n",
        "ops/proof/x.py": "A = 1\n",
        "portal/app/src/a.ts": "a\n",
        "portal/app/proof/a.mjs": "a\n",
        "docs/a.yaml": "a: 1\n",
    }
    cases.same(
        second,
        "files with a part, proofs and lists",
        found=lambda: week({**fine, **record}),
        expected=["0 without a part", "0 built without a record"],
    )
    more = {"ingestion_old.py": "A = 1\n", "portal/app/src/a.tsx": "a\n"}
    cases.same(
        second,
        "names that only begin like a part",
        found=lambda: week({**more, **record})[0],
        expected="2 without a part: ingestion_old.py, portal/app/src/a.tsx",
    )
    listed = "1 built without a record: REG-04"
    cases.same(
        third,
        "REG-04",
        found=lambda: "listed when no record" if week({}) == ["0 without a part", listed] else week({}),
        expected="listed when no record",
    )
    proof = "ops/proof/register/state.py"
    backlog = {f"{FOLDER}/03_BACKLOG.json": ticket(proof)}
    cases.same(third, "a proof that is not there yet", found=lambda: week(backlog)[1], expected=listed)
    cases.same(
        third, "a proof", found=lambda: week({**backlog, proof: "A = 1\n"})[1], expected="0 built without a record"
    )
    named = {f"{FOLDER}/01_SRS.md": SRS.replace("SD-LIN-01", "docs/landing.md")}
    cases.same(third, "a document as the record", found=lambda: week(named)[1], expected="0 built without a record")

    def steps() -> list[Any]:
        known = yaml.safe_load((ROOT / "ops/checks/steps.yaml").read_text())
        return [known.get(f"checks.{name}") for name in ("requirement_asked", "design_kept")]

    module = "ops.checks.spec_true"
    expected = [
        {"run": f"{module}:pull_request", "when": "a pull request"},
        {"run": f"{module}:week", "when": "weekly"},
    ]
    cases.same(second, "both have their time", found=steps, expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
