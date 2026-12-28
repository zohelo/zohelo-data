"""The key figures of docs/domains compared with the KPIs (KPI-008): each is there, a draft or missing."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from warehouse.kpi_rules import complete

ROOT = Path(__file__).resolve().parents[2]  # read at every call by the functions without a root
DOCS = Path("docs/domains")
LIST_FILE = Path("warehouse/kpi_rules/key_figures.yaml")
SECTION = "## 2. Key indicators"
REASON_NONE = "neither a KPI nor a reason"


def _entries(root: Path) -> list[dict[str, str]]:
    """The entries of key_figures.yaml, in their order."""
    return yaml.safe_load((root / LIST_FILE).read_text(encoding="utf-8"))


def _table_figures(text: str) -> list[str]:
    """The first column of the table under "## 2. Key indicators", without the head of the table."""
    inside = False
    rows: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.strip() == SECTION
        elif inside and line.startswith("|"):
            rows.append(line)
    return [row.split("|")[1].strip() for row in rows[2:]]


def _figures(root: Path) -> list[tuple[str, str]]:
    """The (domain, figure) of every key indicator in docs/domains, in the order of the files."""
    found: list[tuple[str, str]] = []
    for path in sorted((root / DOCS).glob("*.md")):
        if path.name != "README.md":
            found += [(path.stem, figure) for figure in _table_figures(path.read_text(encoding="utf-8"))]
    return found


def _parts(kpi: str, root: Path) -> list[str] | None:
    """The parts the KPI lacks, or None when the KPI does not exist."""
    try:
        return complete.missing(kpi, root)
    except LookupError:
        return None


def _wrong(entry: dict[str, str], root: Path) -> str | None:
    """Why an entry is a fault: "no KPI <name>" or REASON_NONE; None when it is not one."""
    kpi = entry.get("kpi")
    if isinstance(kpi, str):
        return None if _parts(kpi, root) is not None else f"no KPI {kpi}"
    return None if isinstance(entry.get("missing"), str) else REASON_NONE


def _judge(entry: dict[str, str], root: Path) -> tuple[str, str]:
    """The state ("there", "draft" or "missing") and the text of one entry of the list."""
    kpi = entry.get("kpi")
    if not isinstance(kpi, str):
        reason = entry.get("missing")
        return "missing", f"missing: {reason}" if isinstance(reason, str) else f"missing: {REASON_NONE}"
    parts = _parts(kpi, root)
    if parts is None:
        return "missing", f"missing: no KPI {kpi}"
    lacks = entry.get("lacks")
    if isinstance(lacks, str):
        parts = [*parts, lacks]
    if parts:
        return "draft", f"draft: {kpi}, lacks {', '.join(parts)}"
    return "there", f"there: {kpi}"


def states(root: Path | None = None) -> list[dict[str, str]]:
    """{"domain", "figure", "state", "text"} for every entry, in the order of the list. state is "there", "draft" or
    "missing"; text is "there: gdp_volume_growth", "draft: core_inflation, lacks question" or "missing: <reason>"."""
    base = ROOT if root is None else root
    out: list[dict[str, str]] = []
    for entry in _entries(base):
        state, text = _judge(entry, base)
        out.append({"domain": entry["domain"], "figure": entry["figure"], "state": state, "text": text})
    return out


def check_pull_request(root: Path) -> list[str]:
    """For example "economy, Exports: not in the list"."""
    entries = _entries(root)
    listed = {(entry["domain"], entry["figure"]) for entry in entries}
    unknown = [
        f"{domain}, {figure}: not in the list" for domain, figure in _figures(root) if (domain, figure) not in listed
    ]
    wrong = [
        f"{entry['domain']}, {entry['figure']}: {why}" for entry in entries if (why := _wrong(entry, root)) is not None
    ]
    return [*unknown, *wrong]


def main(arguments: list[str] | None = None) -> int:
    """`python -m warehouse.kpi_rules.key_figures`: prints every key figure with its state."""
    argparse.ArgumentParser(description="Compares the key figures of docs/domains with the KPIs.").parse_args(arguments)
    for entry in states():
        print(f"{entry['domain']}, {entry['figure']}: {entry['text']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
