"""Scenario check of DOCS-012: a change of a KPI shows its numbers before and after.

Written by the architect before the code. Settled here for the coder:

- ops/checks/kpi_numbers.py has `pull_request() -> str | None`, the step checks.kpi_numbers of ops/checks/steps.yaml
  with "when: a pull request". The text stands in the summary of the check; None when the pull request changes no KPI.
- "Before" is the commit where the branch left origin/<BASE_REF>: `git worktree add --detach` into a temporary folder,
  taken away at the end. "After" is ROOT, the folder of this repository, read at every call.
- A KPI is changed when its rows in warehouse/seed_rows/kpi or warehouse/seed_rows/kpi_measure differ (any .csv of the
  folder, by the column kpi_key), or its file warehouse/semantic_models/kpi/<kpi>.yml. When warehouse/kpi.py, a file of
  warehouse/kpi_rules, warehouse/seed_rows/unit, warehouse/seed_rows/unit_map or
  warehouse/models/gold/bridge_kpi_measure.sql differs, every KPI with a stored sample counts as changed.
- The values come from ops/proof/kpi_sample.py: has_sample(kpi), values(store, kpi, folder), SAMPLES. The store
  (ops.proof.store.Store) starts once, and only when a changed KPI has a sample.
- The text has a part for every changed KPI, by name. Without a sample one line:
      births: no sample: numbers not compared
  With one, a line, an empty line and a table with the newest 10 values of both together, the newest first. A value is
  the same one when period, area, source and members are equal; one that is not there is "none":
      unemployment_rate: 2 changed

      | Period | Area | Source | Members | Before | After |
      |---|---|---|---|---|---|
      | 2025-01-01 | PL | ilostat | {} | 3.0 | none |
  "2 changed" counts all values, also those that are not among the 10.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
import importlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof import kpi_sample
from ops.proof.cases import Cases

PROVES = ["ops/checks/kpi_numbers.py", "ops/checks/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
KPI = "unemployment_rate"
SERIES = "warehouse/seed_rows/kpi_measure/ilostat.csv"
HEAD = "kpi_key,source_system,measure_key_pattern,definition,priority,unit_key\n"
SMALL = {
    "warehouse/seed_rows/kpi/_shared.csv": f"kpi_key,unit_key\n{KPI},pct\nbirths,persons\n",
    "warehouse/seed_rows/kpi_measure/gus.csv": f"{HEAD}{KPI},gus,gus:A,,1,\nbirths,gus,gus:B,,1,\n",
    f"warehouse/semantic_models/kpi/{KPI}.yml": "metrics: []\n",
    "warehouse/kpi_rules/order.yaml": "order: {}\n",
    "warehouse/models/gold/other.sql": "select 1\n",
    "docs/model.md": "# Model\n",
}


def git(folder: Path, *command: str) -> None:
    """A command of Git in a folder."""
    name = ["-c", "user.name=proof", "-c", "user.email=proof@example.org"]
    subprocess.run(["git", *name, *command], cwd=folder, check=True, capture_output=True)


def summary(fill: Callable[[Path], None], change: Callable[[Path], None], known: Any = None) -> str | None:
    """The text for a branch with this change. `known`: the values by "before" and "after", instead of the store."""
    with tempfile.TemporaryDirectory() as home:
        root = Path(home) / "work"
        root.mkdir()
        fill(root)
        git(root, "init", "-q", "-b", "work")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "main")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        change(root)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "change", "--allow-empty")
        module = importlib.import_module("ops.checks.kpi_numbers")
        asked: list[Path] = []

        def values(_: Any, kpi: str, folder: Path = root) -> list[dict[str, Any]]:
            asked.append(Path(folder))
            return known["after" if Path(folder).resolve() == root.resolve() else "before"]

        store = mock.Mock(side_effect=lambda: contextlib.nullcontext("store"))
        instead = {"Store": store, "values": values, "has_sample": lambda kpi: kpi == KPI}
        patches = [mock.patch.object(module, "ROOT", root), mock.patch.dict(os.environ, {"BASE_REF": "main"})]
        if known:
            patches += [mock.patch("ops.proof.store.Store", store)]
            for name, one in instead.items():
                patches += [mock.patch.object(kpi_sample, name, one)]
                patches += [mock.patch.object(module, name, one)] if hasattr(module, name) else []
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            text = module.pull_request()
        left = [folder for folder in asked if folder.resolve() != root.resolve() and folder.exists()]
        if left:
            return f"left behind: {left[0]}"
        if known and store.call_count != bool(asked):
            return f"the store was started {store.call_count} times"
    return text


def small(root: Path) -> None:
    """A repository with two KPIs."""
    for name, text in SMALL.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def replaced(name: str, old: str, new: str) -> Callable[[Path], None]:
    """A change of one file."""

    def change(root: Path) -> None:
        text = (root / name).read_text(encoding="utf-8")
        assert old in text, f"{name} has no {old}"
        (root / name).write_text(text.replace(old, new), encoding="utf-8")

    return change


def whole(root: Path) -> None:
    """The programs and lists of this repository."""
    left_out = shutil.ignore_patterns("target", "logs", "__pycache__", "dbt_packages")
    for name in ("warehouse", "ingestion", "ops"):
        shutil.copytree(ROOT / name, root / name, ignore=left_out)
    for name in ("run.py", "requirements.txt", "pyproject.toml", ".gitignore"):
        shutil.copy(ROOT / name, root / name)


def without_series(root: Path) -> None:
    """The KPI loses one of its series."""
    for path in (root / "warehouse/seed_rows/kpi_measure").glob("*.csv"):
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [line for line in lines if not line.startswith(f"{KPI},ilostat,ilostat:une_deap_sex_age_rt_a:")]
        path.write_text("".join(kept), encoding="utf-8")


def value(year: int, number: float, source: str = "gus") -> dict[str, Any]:
    """One value of a KPI."""
    return {"period": f"{year}-01-01", "area": "PL", "source": source, "members": "{}", "value": number}


def short(text: str | None) -> str:
    """The rows of the tables and the words above them."""
    lines = (text or "").splitlines()
    rows = [line for line in lines if line.startswith("| ") and not line.startswith("| Period")]
    words = [line.partition(": ")[2] for line in lines if line.startswith(f"{KPI}: ")]
    return f'table with {len(rows)} rows, "{", ".join(words)}"'


def real() -> list[str | bool]:
    """The whole way in the temporary store: a KPI loses the series with the two values of ILO."""
    text = summary(whole, without_series) or ""
    return [short(text), "| 2025-01-01 | PL | ilostat | {} | 3.0 | none |" in text, "| 3.1 | 3.1 |" in text]


BEFORE = [value(year, float(year)) for year in range(2025, 2010, -1)]
AFTER = [value(2026, 1.0), *BEFORE[1:14], value(2011, 7.0)]
ROWS = {"before": BEFORE, "after": AFTER}
SEEN = """unemployment_rate: 3 changed

| Period | Area | Source | Members | Before | After |
|---|---|---|---|---|---|
| 2026-01-01 | PL | gus | {} | none | 1.0 |
| 2025-01-01 | PL | gus | {} | 2025.0 | none |
| 2024-01-01 | PL | gus | {} | 2024.0 | 2024.0 |"""


def main() -> int:
    """All scenarios of DOCS-012."""
    cases = Cases()
    first, second, third = "S-DOCS-012-1", "S-DOCS-012-2", "S-DOCS-012-3"
    cases.same(first, "10 values, 2 changed", found=real, expected=['table with 10 rows, "2 changed"', True, True])
    measure = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:A", "gus:C")
    cases.same(
        first,
        "a new value, a lost one and an old one that changed",
        found=lambda: "\n".join((summary(small, measure, ROWS) or "").strip().splitlines()[:7]),
        expected=SEEN,
    )
    cases.same(
        first, "more than 10", found=lambda: short(summary(small, measure, ROWS))[:18], expected="table with 10 rows"
    )
    for words, change in {
        "the KPI itself": replaced("warehouse/seed_rows/kpi/_shared.csv", f"{KPI},pct", f"{KPI},pct_gdp"),
        "its description": replaced(f"warehouse/semantic_models/kpi/{KPI}.yml", "[]", "[a]"),
        "the rules of all": replaced("warehouse/kpi_rules/order.yaml", "{}", "{births: [gus]}"),
    }.items():
        same = {"before": BEFORE, "after": BEFORE}
        cases.same(
            first,
            f"changed: {words}",
            found=lambda change=change, same=same: short(summary(small, change, same)),
            expected='table with 10 rows, "0 changed"',
        )

    def tables(change: Callable[[Path], None]) -> str:
        text = summary(small, change, ROWS)
        return f"{(text or '').count('| Period |')} tables" + (f" but {text!r}" if text is not None else "")

    cases.same(
        second, "docs only", found=lambda: tables(replaced("docs/model.md", "Model", "Gold")), expected="0 tables"
    )
    another = replaced("warehouse/models/gold/other.sql", "1", "2")
    cases.same(second, "a table of another kind", found=lambda: tables(another), expected="0 tables")
    births = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:B", "gus:D")
    cases.same(
        third,
        "no sample",
        found=lambda: '"' + (summary(small, births, ROWS) or "").strip().removeprefix("births: ") + '"',
        expected='"no sample: numbers not compared"',
    )
    both = replaced("warehouse/seed_rows/kpi_measure/gus.csv", "gus:", "gus:x")
    cases.same(
        third,
        "one with and one without",
        found=lambda: [line for line in (summary(small, both, ROWS) or "").splitlines() if ": " in line],
        expected=["births: no sample: numbers not compared", f"{KPI}: 3 changed"],
    )
    cases.same(first, "the sample is stored", found=lambda: kpi_sample.has_sample(KPI), expected=True)
    cases.same(
        first,
        "started in the check of a pull request",
        found=lambda: yaml.safe_load((ROOT / "ops/checks/steps.yaml").read_text())["checks.kpi_numbers"],
        expected={"run": "ops.checks.kpi_numbers:pull_request", "when": "a pull request"},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
