"""Scenario check of DOCS-008: an answer to the owner has three parts and no technical words.

Written by the architect before the code. The forms are done already, and the text of docs/answers.md is prepared: it
holds the three parts and the list of technical words with plain ones. Settled here for the coder:

- `python -m ops.checks.plain_answer <file>` reads one answer (Markdown) and prints "good" and ends with 0, or prints
  one line for each fault and ends with 1. `main(arguments: list[str] | None = None) -> int` is started the same way.
- The parts are the headings of the level 2 or 3 "What was found", "What will happen" and "What you have to do", in this
  order, each with a text below it:
      refused: the part "What you have to do" is missing
      refused: the part "What will happen" is empty
      refused: the parts are not in their order
  An answer that asks nothing of the owner says so: "Nothing."
- The words come from the first table of docs/answers.md: | Technical word | Plain words |. ROOT is read at every call.
  A word counts in small and capital letters, as a whole word also with an "s" at its end, and not inside `code`, a web
  address or a longer word. Each is named once, in the order of the list:
      refused: "idempotent": say "can be repeated without harm"
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

from ops.proof.cases import Cases

PROVES = ["ops/checks/plain_answer.py", "docs/answers.md"]
ROOT = Path(__file__).resolve().parents[3]
FOUND = "## What was found\n\nThe page of GUS did not answer on 24 Dec.\n\n"
WILL = "## What will happen\n\nThe next try is on 31 Dec.\n\n"
DO = "## What you have to do\n\nNothing.\n"
MISSING = 'refused: the part "What you have to do" is missing'
LIST = """# Answers

| Technical word | Plain words |
|---|---|
| flour | what bread is made of |

| A | B |
|---|---|
| c | d |
"""


def said(answer: str, root: Path | None = None) -> list[str]:
    """What the program says about this answer, and "ends with ..." when the end does not fit."""
    module = importlib.import_module("ops.checks.plain_answer")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "answer.md"
        file.write_text(answer, encoding="utf-8")
        printed = io.StringIO()
        with mock.patch.object(module, "ROOT", root or ROOT), redirect_stdout(printed), redirect_stderr(printed):
            code = module.main([str(file)])
    lines = [line for line in printed.getvalue().splitlines() if line.strip()]
    return lines + ([f"ends with {code}"] if code != (lines != ["good"]) else [])


def refused(answer: str) -> str:
    """Short: refused, with the number of its faults when there is more than one."""
    lines = said(answer)
    return "refused" if len(lines) == 1 and lines[0] == MISSING else "; ".join(lines)


def words(text: str) -> list[str]:
    """The plain words that are proposed for an answer that says this."""
    lines = said(FOUND + text + "\n\n" + WILL + DO)
    return [line.partition(": say ")[2] or line for line in lines]


def own_list() -> list[str]:
    """The words of another list: they are read from the document."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "docs").mkdir()
        (root / "docs/answers.md").write_text(LIST, encoding="utf-8")
        return said(FOUND + "Flour is idempotent, c.\n" + WILL + DO, root)


def started() -> str:
    """The program as a person starts it."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "answer.md"
        file.write_text(FOUND + WILL + DO, encoding="utf-8")
        command = [sys.executable, "-m", "ops.checks.plain_answer", str(file)]
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    return f"{done.stdout.strip()}, {done.returncode}"


def main() -> int:
    """The scenarios of DOCS-008."""
    cases = Cases()
    second, third = "S-DOCS-008-2", "S-DOCS-008-3"
    cases.same(second, "2 of 3 parts", found=lambda: refused(FOUND + WILL), expected="refused")
    cases.same(second, "all parts", found=lambda: said(FOUND + WILL + DO), expected=["good"])
    cases.same(
        second,
        "headings of the third level",
        found=lambda: said((FOUND + WILL + DO).replace("##", "###")),
        expected=["good"],
    )
    cases.same(
        second,
        "only words in a line",
        found=lambda: refused(FOUND + WILL + "What you have to do: nothing"),
        expected="refused",
    )
    cases.same(
        second,
        "a part without a text",
        found=lambda: said(FOUND + "## What will happen\n\n" + DO),
        expected=['refused: the part "What will happen" is empty'],
    )
    cases.same(
        second,
        "another order",
        found=lambda: said(FOUND + DO + "\n" + WILL),
        expected=["refused: the parts are not in their order"],
    )
    cases.same(second, "started by hand", found=started, expected="good, 0")
    plain = '"can be repeated without harm"'
    cases.same(third, '"idempotent"', found=lambda: words("The step is idempotent.")[0], expected=plain)
    cases.same(
        third,
        "the whole line",
        found=lambda: said(FOUND + "Idempotent, idempotent.\n" + WILL + DO),
        expected=[f'refused: "idempotent": say {plain}'],
    )
    cases.same(third, "two words", found=lambda: len(words("The pipelines and the commit.")), expected=2)
    kept = "See `idempotent`, https://a.example/commit and the committee."
    cases.same(third, "code, an address and a longer word", found=lambda: words(kept), expected=["good"])
    cases.same(
        third,
        "the list is read from the document",
        found=own_list,
        expected=['refused: "flour": say "what bread is made of"'],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
