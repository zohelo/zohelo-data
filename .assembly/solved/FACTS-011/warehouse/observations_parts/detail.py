"""The finest detail of the publisher: at which detail each source with statistics is loaded into Gold (FACTS-011).

detail.yaml holds one entry per source with statistics, in four directions: area, period, sex and age. A direction is a
word, or {loaded, offered, why, lost} when the source is loaded more coarsely than its publisher offers.
check_pull_request, started by ops/runs/find_rules.py, refuses a source or a direction without an entry, a coarser way
without a reason or without what is lost, and a loss that docs/gold-coverage.md does not show.

    python -m warehouse.observations_parts.detail
prints one line per source, then how many have no entry.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
LIST = "warehouse/observations_parts/detail.yaml"
PAGE = "docs/gold-coverage.md"
SOURCES = "ingestion/sources"
STATISTICS = "gold.observations"  # the activity of a source with statistics; registers do not have it
DIRECTIONS = ("area", "period", "sex", "age")


def _sources(root: Path) -> list[str]:
    """The sources with statistics, in the order of their names."""
    found = []
    for path in sorted((root / SOURCES).glob("*.yaml")):
        settings = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if STATISTICS in (settings.get("activities") or []):
            found.append(path.stem)
    return found


def _entries(root: Path) -> dict[str, Any]:
    """The entries of detail.yaml by source; none when there is no such file."""
    path = root / LIST
    if not path.is_file():
        return {}
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("sources") or {}


def _one_line(text: Any) -> str:
    """The text with single spaces and no line ends; "" when there is none."""
    return "" if text is None else " ".join(str(text).split())


def _words(direction: Any) -> dict[str, str]:
    """The four words of a direction; a plain word is what is loaded."""
    given = direction if isinstance(direction, dict) else {"loaded": direction}
    return {name: _one_line(given.get(name)) for name in ("loaded", "offered", "why", "lost")}


def _fault(direction: Any, page: str) -> str | None:
    """What is wrong with one direction of a source, or None."""
    words = _words(direction)
    offered = words["offered"]
    if not words["loaded"]:
        return "no entry"
    if offered in ("", words["loaded"]):
        return None
    if not words["why"]:
        return f"why not {offered}?"
    if not words["lost"]:
        return f"what is lost without {offered}?"
    return None if words["lost"] in page else "the page does not say what is lost"


def check_pull_request(root: Path) -> list[str]:
    """The faults in the order of the sources and directions, then the entries without a source."""
    sources, entries = _sources(root), _entries(root)
    path = root / PAGE
    page = _one_line(path.read_text(encoding="utf-8")) if path.is_file() else ""
    faults = []
    for source in sources:
        entry = entries.get(source)
        if not entry:
            faults.append(f"{source}: no entry")
            continue
        for name in DIRECTIONS:
            fault = _fault(entry.get(name), page)
            if fault:
                faults.append(f"{source}, {name}: {fault}")
    return faults + [f"{source}: no such source" for source in sorted(set(entries) - set(sources))]


def main() -> int:
    """Prints at which detail each source is loaded, then how many sources have no entry."""
    sources, entries = _sources(ROOT), _entries(ROOT)
    for source in sources:
        entry = entries.get(source) or {}
        print(f"{source}: " + ", ".join(f"{name} {_words(entry.get(name))['loaded'] or '-'}" for name in DIRECTIONS))
    print(f"{sum(not entries.get(source) for source in sources)} without an entry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
