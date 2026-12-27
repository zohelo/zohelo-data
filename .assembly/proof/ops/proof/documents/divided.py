"""Scenario check of DOCS-001: the rules about sources and about Gold stand in files of their own and say the same.

Written by the architect before the code. The names stay the same and can still be reached in ops/repo_check.py, which
runs them in the same order; only the place changes:

    ops/checks/sources.py   register, schedule_reasons, source_declarations, optional_parents
    ops/checks/gold.py      gold_list, gold_blocks, gold_namespaces, value_ranges, registrations

Constants that only these rules use move with them. The new files do not import ops/repo_check.py, and the check is
still started with `python -m ops.repo_check`. `BEFORE` holds what the check said on 27 December 2026, before the
division, about a copy of the repository with planted mistakes: the same 10 lines.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PROVES = ["ops/repo_check.py", "ops/checks/*.py"]
ROOT = Path(__file__).resolve().parents[3]
PLACES = {
    "ops.checks.sources": ["register", "schedule_reasons", "source_declarations", "optional_parents"],
    "ops.checks.gold": ["gold_list", "gold_blocks", "gold_namespaces", "value_ranges", "registrations"],
}
NEW = ["ops/checks/__init__.py", "ops/checks/sources.py", "ops/checks/gold.py"]
LONGEST = 500
ENTRY = """id: {id}
name: Planted
short_name: Planted
status: {status}
family: {family}
kpi: {kpi}
domains: [economy]
licence: {{notes: 'Terms: none'}}
"""
RIGHT = {"status": "approved", "family": "A", "kpi": "false"}
ENTRIES = {
    "zz-001": {"id": "ZZ-009"},
    "zz-002": {"id": "ZZ-002", "status": "maybe"},
    "zz-003": {"id": "ZZ-003", "family": "Z"},
    "zz-004": {"id": "ZZ-004", "kpi": "sometimes"},
}
SHARED = "(its source's ingestion/sources/<source>.yaml, or warehouse.yaml for a shared model)"
BEFORE = [
    "register: ingestion/register/zz-001.yaml: id 'ZZ-009', the file is named zz-001",
    "register: ZZ-002: status 'maybe'",
    "register: ZZ-003: family 'Z'",
    "register: ZZ-004: kpi 'sometimes'",
    f"full_rebuild: model poc_map_planted is not incremental and has no row ceiling {SHARED}",
    f"full_rebuild: model zz_planted is not incremental and has no row ceiling {SHARED}",
    "gold: gold.poc_map_planted is built by the dbt project but not listed (`gold:` of its source's "
    "ingestion/sources/<source>.yaml, or warehouse.yaml `gold` for a shared table)",
    "warehouse/models/silver/zz_planted.sql: Silver model silver.zz_planted is in no source's `silver:` list "
    "(ingestion/sources/<source>.yaml)",
    "warehouse/models/gold/poc_map_planted.sql: a Gold staging model; it belongs in warehouse/models/gold_stage/ "
    "(docs/model.md)",
    "warehouse/publish.py: names gold_stage; the published files are read from the namespace gold only",
]
LOOK = """
import json, sys
from pathlib import Path
from ops import repo_check
here = Path.cwd()
files = [p.relative_to(here) for p in here.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
said = repo_check.configuration(files) + repo_check.gold_namespaces(files)
places = {name: getattr(repo_check, name).__module__ for name in json.loads(sys.argv[1])}
print(json.dumps({"said": said, "places": places}))
"""


def copy(folder: Path) -> None:
    """The files of the repository, without the app of the portal and the specification."""
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    for name in listed.stdout.splitlines():
        if (ROOT / name).is_file() and not name.startswith(("portal/app/", ".spec-engine/")):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, folder / name)


def plant(folder: Path) -> None:
    """The mistakes that give the ten lines: four entries of the register, three about tables."""
    for name, change in ENTRIES.items():
        text = ENTRY.format(**{**RIGHT, **change})
        (folder / "ingestion/register" / f"{name}.yaml").write_text(text, encoding="utf-8")
    for name in ("silver/zz_planted.sql", "gold/poc_map_planted.sql"):
        (folder / "warehouse/models" / name).write_text("select 1 as one\n", encoding="utf-8")
    with (folder / "warehouse/publish.py").open("a", encoding="utf-8") as text:
        text.write("# gold_stage\n")


def look(planted: bool) -> dict:
    """What the check says about a copy, and where its rules stand."""
    names = json.dumps([name for names in PLACES.values() for name in names])
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root)
        copy(folder)
        if planted:
            plant(folder)
        command = [sys.executable, "-c", LOOK, names]
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=200, check=False)
    if done.returncode:
        return {"said": ["the check broke: " + done.stderr.strip().splitlines()[-1]], "places": {}}
    return json.loads(done.stdout.splitlines()[-1])


def length(name: str) -> str:
    """Whether a new file is there and short enough."""
    if not (ROOT / name).is_file():
        return "missing"
    lines = len((ROOT / name).read_text(encoding="utf-8").splitlines())
    return "500 or fewer" if lines <= LONGEST else f"{lines} lines"


def moved(places: dict[str, str]) -> list[str]:
    """The rules that do not stand in their new file."""
    return [
        f"{name} stands in {places.get(name)}"
        for new, names in PLACES.items()
        for name in names
        if places.get(name) != new
    ]


def old_name() -> list[str]:
    """New files that name the old program of the backlog; a missing file counts as well."""
    return [n for n in NEW if not (ROOT / n).is_file() or "backlog_sync" in (ROOT / n).read_text(encoding="utf-8")]


def main() -> int:
    """Look at a clean copy and at one with mistakes, and print one line for each case."""
    clean, planted = look(planted=False), look(planted=True)
    missing = moved(clean["places"])
    cases = [
        ("S-DOCS-001-1 the repository as it is: 0 problems, said by the new files", (clean["said"], missing), ([], [])),
        ("S-DOCS-001-1 no new file names backlog_sync", old_name(), []),
        ("S-DOCS-001-2 10 mistakes: the same 10 lines", (sorted(planted["said"]), missing), (sorted(BEFORE), [])),
        *((f"S-DOCS-001-3 {name}", length(name), "500 or fewer") for name in NEW),
    ]
    failed = 0
    for name, found, expected in cases:
        failed += found != expected
        print(f"{'ok' if found == expected else 'FAILED'} {name}")
        if found != expected:
            print(f"  expected {expected}\n  found    {found}")
    print(f"{len(cases)} cases, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
