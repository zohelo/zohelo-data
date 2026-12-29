"""The check of a pull request that changes a KPI: its values before and after, from the stored samples.

The values are built once with the programs of the branch's start and once with those of this tree, in the temporary
store (ops/proof/store.py). The text has a part for every changed KPI; None when the pull request changes no KPI.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from ops.proof import kpi_sample
from ops.proof.store import Store

ROOT = Path(__file__).resolve().parents[2]
KPI_FOLDERS = ("warehouse/seed_rows/kpi", "warehouse/seed_rows/kpi_measure")
SEMANTIC = "warehouse/semantic_models/kpi"
SHARED_FOLDERS = ("warehouse/kpi_rules", "warehouse/seed_rows/unit", "warehouse/seed_rows/unit_map")
SHARED_FILES = ("warehouse/kpi.py", "warehouse/models/gold/bridge_kpi_measure.sql")
SHOWN = 10  # the newest values of a KPI that the table shows
TABLE_HEAD = ("| Period | Area | Source | Members | Before | After |", "|---|---|---|---|---|---|")


def _git(*command: str) -> str:
    """Runs a command of Git in this repository and gives what it printed."""
    return subprocess.run(["git", *command], cwd=ROOT, capture_output=True, text=True, check=True, timeout=600).stdout


def _files(tree: Path, name: str) -> dict[str, bytes]:
    """The files under a path of a tree (one file, or every file of a folder), by their path."""
    path = tree / name
    if path.is_file():
        return {name: path.read_bytes()}
    return {
        found.relative_to(tree).as_posix(): found.read_bytes()
        for found in sorted(path.rglob("*"))
        if found.is_file() and found.suffix != ".pyc"
    }


def _rows(tree: Path) -> dict[str, list[str]]:
    """The rows of the KPI lists of a tree, by KPI, each one as text, in no particular order."""
    found: dict[str, list[str]] = {}
    for folder in KPI_FOLDERS:
        for path in sorted((tree / folder).glob("*.csv")):
            with path.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    found.setdefault(row["kpi_key"], []).append(repr(sorted(row.items())))
    return {kpi: sorted(texts) for kpi, texts in found.items()}


def _stems(tree: Path) -> set[str]:
    """The KPIs that have a semantic file in a tree."""
    return {path.stem for path in (tree / SEMANTIC).glob("*.yml")}


def _changed(before: Path) -> list[str]:
    """The KPIs whose rows or semantic file differ from the branch's start, or all sampled ones when a shared input
    differs; sorted."""
    old, new = _rows(before), _rows(ROOT)
    names = set(old) | set(new) | _stems(before) | _stems(ROOT)
    if any(_files(before, name) != _files(ROOT, name) for name in (*SHARED_FOLDERS, *SHARED_FILES)):
        return sorted(name for name in names if kpi_sample.has_sample(name))
    return sorted(
        name
        for name in names
        if old.get(name) != new.get(name)
        or _files(before, f"{SEMANTIC}/{name}.yml") != _files(ROOT, f"{SEMANTIC}/{name}.yml")
    )


def _by_key(rows: list[dict[str, Any]]) -> dict[tuple[str, str, str, str], Any]:
    """The value of each row, by its period, area, source and members."""
    return {(row["period"], row["area"], row["source"], row["members"]): row["value"] for row in rows}


def _text(value: Any) -> str:
    """A value as the table shows it; none where there is no value."""
    return "none" if value is None else str(value)


def _unsampled(kpi: str) -> str:
    """The line of a changed KPI that has no stored sample."""
    return f"{kpi}: no sample: numbers not compared"


def _section(store: Store, kpi: str, before: Path) -> str:
    """The lines of one changed KPI: how many values changed, and the newest ones before and after."""
    if not kpi_sample.has_sample(kpi):
        return _unsampled(kpi)
    old = _by_key(kpi_sample.values(store, kpi, before))
    new = _by_key(kpi_sample.values(store, kpi, ROOT))
    keys = sorted(set(old) | set(new), key=lambda key: tuple(map(str, key)), reverse=True)
    changed = sum(old.get(key) != new.get(key) for key in keys)
    lines = [f"{kpi}: {changed} changed", "", *TABLE_HEAD]
    lines += [
        f"| {' | '.join(map(str, key))} | {_text(old.get(key))} | {_text(new.get(key))} |" for key in keys[:SHOWN]
    ]
    return "\n".join(lines)


def _report(before: Path) -> str | None:
    """The text of the check for the KPIs that changed; None when none did."""
    changed = _changed(before)
    if not changed:
        return None
    if not any(kpi_sample.has_sample(kpi) for kpi in changed):
        return "\n\n".join(_unsampled(kpi) for kpi in changed)
    with Store() as store:
        return "\n\n".join(_section(store, kpi, before) for kpi in changed)


def pull_request() -> str | None:
    """The text of the check of a pull request: the KPIs it changes, before and after; None when it changes none."""
    base = os.environ["BASE_REF"]
    start = _git("merge-base", f"origin/{base}", "HEAD").strip()
    with tempfile.TemporaryDirectory() as folder:
        before = Path(folder) / "before"
        _git("worktree", "add", "--detach", str(before), start)
        try:
            return _report(before)
        finally:
            _git("worktree", "remove", "--force", str(before))
