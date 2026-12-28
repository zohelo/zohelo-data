"""Scenario check of DOCS-016: one place for every fact.

Written by the architect before the code. Settled here for the coder:

- ops/checks/one_place.py has `check_pull_request(root: Path) -> list[str]` (.assembly/agreed/ops/runs/find_rules.py).
- Terms: a cell of 120 characters or more in warehouse/seed_rows/licence/*.csv that also stands in a file of
  ingestion/register: "ingestion/register/plg-001.yaml: keep it in the list of terms". Breaks between lines and the
  number of spaces do not matter, a web address is no text of terms.
- Files made by a script: ops/checks/made_by_script.yaml is a list of
      - files: [warehouse/semantic_models/gold.yml, warehouse/semantic_models/kpi, warehouse/models/gold/facts]
        run: python -m warehouse.semantic
        check: python -m warehouse.semantic --check
  The command "check" runs in root, once each, with the Python that runs the rule. When it does not end with 0:
  "warehouse/semantic_models/gold.yml, warehouse/semantic_models/kpi, warehouse/models/gold/facts: run python -m
  warehouse.semantic". Without the file there is nothing to check.
- Documents: the same paragraph of more than 3 lines in two documents (*.md, without folders whose name begins with a
  dot, and node_modules): "docs/gold-coverage.md and docs/model.md: 2 places hold the same paragraph", the names in
  their order. A paragraph ends at an empty line; where its lines break does not matter.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import tempfile

from ops.proof.cases import Cases

PROVES = ["ops/checks/one_place.py", "ops/checks/made_by_script.yaml"]
ROOT = Path(__file__).resolve().parents[3]
PARAGRAPH = "A fact has one place.\nEvery other place links to it.\nSo it is changed once.\nAnd nobody has to search."


def faults(files: dict[str, str]) -> list[str]:
    """What is refused in a folder with these files."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        found = importlib.import_module("ops.checks.one_place").check_pull_request(root)
        started = (root / "STARTED").read_text().count("started") if (root / "STARTED").exists() else 0
    return [*found, f"started {started} times"] if started > 1 else list(found)


def ends(files: dict[str, str]) -> str:
    """The same as one text."""
    found = faults(files)
    return "refused: " + "; ".join(found) if found else "passes"


def main() -> int:
    """All scenarios of DOCS-016."""
    cases = Cases()
    third = "S-DOCS-016-3"
    pair = {"docs/model.md": f"# A\n\n{PARAGRAPH}\n", "docs/gold-coverage.md": f"Other words.\n\n{PARAGRAPH}\n\nMore."}
    cases.same(
        third,
        "docs/model.md and docs/gold-coverage.md",
        found=lambda: ends(pair).removeprefix("refused: "),
        expected="docs/gold-coverage.md and docs/model.md: 2 places hold the same paragraph",
    )
    broken = PARAGRAPH.replace("\n", " ").replace(". ", ".\n  ").replace("it is", "it\nis")
    cases.same(
        third,
        "with other breaks between the lines",
        found=lambda: len(faults({**pair, "docs/model.md": broken})),
        expected=1,
    )
    short = PARAGRAPH.rsplit("\n", 1)[0]
    cases.same(
        third,
        "3 lines, one document twice, a hidden folder",
        found=lambda: faults(
            {"a.md": short, "b.md": short, "c.md": f"{PARAGRAPH}\n\n{PARAGRAPH}", ".claude/d.md": PARAGRAPH}
        ),
        expected=[],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
