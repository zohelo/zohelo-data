"""Checks that the page of every source with own download says what the owner does.

The page of a source is docs/sources/<source>.md and has a part "## Own download" with three numbered steps: the address
of the page to open, the file to save (its name fits the manual pattern of the source), and the folder
01_landing/<source>/manual/<YYYY-MM-DD>/ to put it in. check_pull_request gives one text for each page that is refused.
"""

from __future__ import annotations

import fnmatch
from pathlib import Path
import re
from typing import Any

import yaml

SOURCES = Path("ingestion/sources")
PAGES = Path("docs/sources")
HEADING = "## Own download"
STEP = re.compile(r"^\d+\. ")
CONTINUED = re.compile(r"^ +\S")
QUOTED = re.compile(r"`([^`]+)`")


def _get(mapping: Any, key: str) -> Any:
    """The value of key when mapping is a dict, else None."""
    return mapping.get(key) if isinstance(mapping, dict) else None


def _own_pattern(entry: Any) -> str | None:
    """The manual file pattern of a source with own download, or None when it has none."""
    files = _get(_get(_get(entry, "extraction"), "bulk_file"), "files")
    if not isinstance(files, list):
        return None
    for item in files:
        pattern = _get(item, "manual")
        if isinstance(pattern, str):
            return pattern
    return None


def _steps(text: str) -> list[str] | None:
    """The numbered steps of the part Own download with their indented lines, or None when there is no such part."""
    lines = text.splitlines()
    if HEADING not in lines:
        return None
    body: list[str] = []
    for line in lines[lines.index(HEADING) + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    steps: list[str] = []
    joining = False
    for line in body:
        if STEP.match(line):
            steps.append(line)
            joining = True
        elif joining and CONTINUED.match(line):
            steps[-1] += " " + line.strip()
        else:
            joining = False
    return steps


def _missing(source: str, steps: list[str], pattern: str) -> str | None:
    """Why the three steps do not say what the owner does, or None when they do."""
    if len(steps) != 3:
        return f"the part has {len(steps)} steps, not 3"
    address, file, folder = steps
    if "https://" not in address:
        return "the first step has no address https://"
    if not any(fnmatch.fnmatch(name, pattern) for name in QUOTED.findall(file)):
        return f"the second step names no file that fits {pattern}"
    if f"01_landing/{source}/manual/" not in folder:
        return f"the third step has no folder 01_landing/{source}/manual/"
    return None


def _fault(root: Path, source: str, pattern: str) -> str | None:
    """The text of the fault of the page of source, or None when the page is right."""
    name = f"{source}.md"
    page = root / PAGES / name
    if not page.is_file():
        return f"{name}: the page is missing"
    steps = _steps(page.read_text(encoding="utf-8"))
    if steps is None:
        return f'{name}: no part "Own download"'
    reason = _missing(source, steps, pattern)
    return f"{name}: {reason}" if reason else None


def check_pull_request(root: Path) -> list[str]:
    """One text for each page of a source with own download that does not say what the owner does."""
    faults: list[str] = []
    for path in sorted((root / SOURCES).glob("*.yaml")):
        pattern = _own_pattern(yaml.safe_load(path.read_text(encoding="utf-8")))
        if pattern is None:
            continue
        fault = _fault(root, path.stem, pattern)
        if fault:
            faults.append(fault)
    return faults
