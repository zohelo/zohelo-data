"""Scenario check of DOCS-006: one place for every fact.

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
import shutil
import tempfile

import yaml

from ops.proof.cases import Cases

PROVES = ["ops/checks/one_place.py", "ops/checks/made_by_script.yaml"]
ROOT = Path(__file__).resolve().parents[3]
LIST = "ops/checks/made_by_script.yaml"
TERMS = (
    "The data may be reused for any purpose, also a commercial one, when the source is named together with the day of "
    "the download and every change that was made to it is stated."
)
CSV = f'licence_key,name,url,attribution_text\na,Short name,https://a.example/{"long" * 30},"{TERMS}"\n'
PARAGRAPH = "A fact has one place.\nEvery other place links to it.\nSo it is changed once.\nAnd nobody has to search."
MAKER = """import sys
from pathlib import Path
made = "made of " + Path("from.txt").read_text()
if "--check" in sys.argv:
    with open("STARTED", "a") as file:
        print("started", file=file)
    print("differs")
    sys.exit(Path("made.txt").read_text() != made)
"""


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


def register(text: str) -> dict[str, str]:
    """A list of terms and an entry of the register with this text."""
    entry = yaml.safe_dump({"id": "PLG-001", "licence": {"notes": text}}, width=60)
    return {"warehouse/seed_rows/licence/_shared.csv": CSV, "ingestion/register/plg-001.yaml": entry}


def script(made: str, more: int = 0) -> dict[str, str]:
    """A file that a script makes from another one, and its line in the list."""
    line = {"files": ["made.txt"], "run": "python -m maker", "check": "python -m maker --check"}
    return {
        "maker.py": MAKER,
        "from.txt": "flour",
        "made.txt": made,
        LIST: yaml.safe_dump([line, *[{**line, "files": ["other.txt"]}] * more]),
    }


def semantic(change: bool) -> str:
    """The real list on a copy of this repository, with one of its made files changed by hand or not."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        left_out = shutil.ignore_patterns("target", "__pycache__", "proof", "to_landing", "dbt_packages")
        for name in ("warehouse", "ops", "ingestion"):
            shutil.copytree(ROOT / name, root / name, ignore=left_out)
        made = root / "warehouse/semantic_models/gold.yml"
        if change:
            made.write_text(made.read_text().replace("description:", "description: my own", 1))
        found = importlib.import_module("ops.checks.one_place").check_pull_request(root)
    named = [text for text in found if "semantic_models/gold.yml" in text]
    return "refused: " + "; ".join(text.split(": ", 1)[1] for text in named) if named else "passes"


def main() -> int:
    """All scenarios of DOCS-006."""
    cases = Cases()
    first, second, third = "S-DOCS-006-1", "S-DOCS-006-2", "S-DOCS-006-3"
    cases.same(
        first,
        "same text twice",
        found=lambda: ends(register(f"Read on 1 Dec. {TERMS}")).replace("ingestion/register/plg-001.yaml: ", ""),
        expected="refused: keep it in the list of terms",
    )
    cases.same(
        first,
        "with the file",
        found=lambda: faults(register(TERMS)),
        expected=["ingestion/register/plg-001.yaml: keep it in the list of terms"],
    )
    cases.same(
        first,
        "a short name and a web address",
        found=lambda: ends(register(f"Short name, https://a.example/{'long' * 30}")),
        expected="passes",
    )
    cases.same(first, "another text", found=lambda: ends(register(TERMS.replace("any", "one"))), expected="passes")
    cases.same(
        second,
        "semantic_models/gold.yml changed",
        found=lambda: semantic(True),
        expected="refused: run python -m warehouse.semantic",
    )
    cases.same(second, "nothing changed by hand", found=lambda: semantic(False), expected="passes")
    cases.same(
        second,
        "another script",
        found=lambda: ends(script("made of sugar")),
        expected="refused: made.txt: run python -m maker",
    )
    cases.same(second, "as the script makes it", found=lambda: ends(script("made of flour")), expected="passes")
    cases.same(
        second,
        "one command for two lines runs once",
        found=lambda: faults(script("made of sugar", more=1)),
        expected=["made.txt: run python -m maker", "other.txt: run python -m maker"],
    )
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
