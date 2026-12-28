"""What depends on a table or KPI that a pull request removes or changes (CAT-003)."""

from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

from warehouse.catalogue import links

KPI_DIR = "warehouse/semantic_models/kpi"
KPI_PREFIX = "kpi:"
FILE_PREFIX = "file:"
BASE_BRANCH = "origin/main"


def _read(path: Path) -> str:
    """The text of a file."""
    return path.read_text(encoding="utf-8")


def _sources(root: Path) -> dict[str, str]:
    """The text of the model file of each table and of each KPI file, by the table name or "kpi:<key>"."""
    found = {name: _read(root / rel) for rel, name in links.models(root).items()}
    for path in sorted((root / KPI_DIR).glob("*.yml")):
        found[f"{KPI_PREFIX}{path.stem}"] = _read(path)
    return found


def _kpi_names(steps: list[tuple[str, str]]) -> set[str]:
    """The KPIs that a step names, as "kpi:<key>"."""
    return {name for step in steps for name in step if name.startswith(KPI_PREFIX)}


def _published(steps: list[tuple[str, str]]) -> set[str]:
    """The KPIs that have a step to their file latest.json, as "kpi:<key>"."""
    return {frm for frm, to in steps if frm.startswith(KPI_PREFIX) and to.startswith(FILE_PREFIX)}


def _removed(
    before_src: dict[str, str], now_src: dict[str, str], before: list[tuple[str, str]], now: list[tuple[str, str]]
) -> set[str]:
    """The tables that the pull request no longer makes, and the KPIs whose steps it takes away."""
    tables = {name for name in before_src.keys() - now_src.keys() if not name.startswith(KPI_PREFIX)}
    return tables | (_kpi_names(before) - _kpi_names(now))


def _kpis_of(name: str, steps: list[tuple[str, str]]) -> list[str]:
    """The keys of the KPIs that depend on name, the nearest first."""
    return [item.removeprefix(KPI_PREFIX) for item in links.after(name, steps) if item.startswith(KPI_PREFIX)]


def _line(verb: str, name: str, kpis: list[str]) -> str:
    """The line of one removed or changed name: the KPIs that depend on it, or "used by no KPI"."""
    if not kpis:
        return f"{verb} {name}: used by no KPI"
    word = "KPI" if len(kpis) == 1 else "KPIs"
    return f"{verb} {name}: {len(kpis)} {word}: {', '.join(kpis)}"


def _fault(name: str, published: list[str]) -> str:
    """The text of a removed table on which published KPIs depend."""
    word = "KPI" if len(published) == 1 else "KPIs"
    return f"{name} is removed but used by published {word} {', '.join(published)}"


def _base(root: Path) -> str:
    """The commit where the branch left main: its merge base with origin/main or with the base of the pull request."""
    base = os.environ.get("GITHUB_BASE_REF")
    ref = f"origin/{base}" if base else BASE_BRANCH
    done = subprocess.run(["git", "merge-base", "HEAD", ref], cwd=root, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _unpack(root: Path, folder: Path) -> None:
    """Unpacks the files of the commit where the branch left main into folder."""
    archive = subprocess.run(["git", "archive", _base(root)], cwd=root, check=True, capture_output=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(folder, filter="data")


def _report(main: Path, root: Path) -> list[str]:
    """Prints what depends on each removed or changed name and answers the faults of the removed tables."""
    before = links.links(main)
    now = links.links(root)
    sources_before = _sources(main)
    sources_now = _sources(root)
    published = _published(before) & _published(now)
    removed = sorted(_removed(sources_before, sources_now, before, now))
    both = sources_before.keys() & sources_now.keys()
    changed = sorted(name for name in both if sources_before[name] != sources_now[name])
    faults: list[str] = []
    for name in removed:
        kpis = _kpis_of(name, before)
        print(_line("remove", name, kpis))
        if not name.startswith(KPI_PREFIX):
            hit = [kpi for kpi in kpis if f"{KPI_PREFIX}{kpi}" in published]
            if hit:
                faults.append(_fault(name, hit))
    for name in changed:
        print(_line("change", name, _kpis_of(name, before)))
    return faults


def check_pull_request(root: Path) -> list[str]:
    """Prints what depends on each table or KPI that the pull request removes or changes; answers the faults."""
    with tempfile.TemporaryDirectory() as folder:
        main = Path(folder)
        _unpack(root, main)
        return _report(main, root)
