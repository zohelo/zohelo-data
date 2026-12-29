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

from ops.proof.cases import Cases
from ops.proof.worlds.documents_spec_true import ASKED, ENTRY, FOLDER, SRS, WORK, asked, changed, ticket

PROVES = ["ops/checks/spec_true.py", "ops/checks/steps.yaml"]


def main() -> int:
    """All scenarios of DOCS-007."""
    cases = Cases()
    first = "S-DOCS-007-1"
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
    proof = "ops/proof/register/state.py"
    {f"{FOLDER}/03_BACKLOG.json": ticket(proof)}

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
