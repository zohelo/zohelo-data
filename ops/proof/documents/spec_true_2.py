"""Scenario check of DOCS-021: the specification stays true.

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

from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.worlds.documents_spec_true import FOLDER, ROOT, SRS, ticket, week

PROVES = ["ops/checks/spec_true.py", "ops/checks/steps.yaml"]


def main() -> int:
    """All scenarios of DOCS-021."""
    cases = Cases()
    second = "S-DOCS-021-2"
    third = "S-DOCS-021-3"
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
