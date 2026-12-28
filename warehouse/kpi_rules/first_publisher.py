"""Which publisher of a KPI comes first (KPI-006). The order is written in first_publisher.yaml, sources by name."""

from __future__ import annotations

import csv
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RULES = Path("warehouse/kpi_rules/first_publisher.yaml")


def _base(root: Path | None) -> Path:
    """The folder to read: root, or the repository when there is none."""
    return ROOT if root is None else root


def _rows(root: Path, name: str) -> list[dict[str, str]]:
    """The rows of every .csv of warehouse/seed_rows/<name>/, read below root."""
    rows: list[dict[str, str]] = []
    for path in sorted((root / "warehouse" / "seed_rows" / name).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as file:
            rows.extend(csv.DictReader(file))
    return rows


def _rule(root: Path) -> tuple[dict[str, list[str]], dict[str, str]]:
    """The written order and the names of the publishers, read from first_publisher.yaml below root."""
    with (root / RULES).open(encoding="utf-8") as file:
        body = yaml.safe_load(file)
    if not isinstance(body, dict):
        raise ValueError(f"{RULES.as_posix()} holds no mapping")
    lines = body.get("order", {})
    labels = body.get("names", {})
    if not isinstance(lines, dict) or not isinstance(labels, dict):
        raise ValueError(f"{RULES.as_posix()}: order and names are mappings")
    return lines, labels


def _publishers(root: Path) -> dict[str, str]:
    """The publisher of every source that has a row in the list source, by its source_key."""
    return {row["source_key"]: row["publisher"] for row in _rows(root, "source")}


def _label(labels: dict[str, str], publisher: str) -> str:
    """The name of a publisher as it is written in the answers."""
    return labels.get(publisher, publisher)


def _sources(root: Path, kpi: str) -> dict[str, int]:
    """Every source with a row of the KPI in kpi_measure, with its smallest priority."""
    found: dict[str, int] = {}
    for row in _rows(root, "kpi_measure"):
        if row["kpi_key"] == kpi:
            priority = int(row["priority"])
            found[row["source_system"]] = min(priority, found.get(row["source_system"], priority))
    return found


def _default(sources: dict[str, int], publishers: dict[str, str]) -> list[str]:
    """One source for each publisher: its source of the smallest priority, the smallest priority first."""
    best: dict[str, tuple[int, str]] = {}
    for source, priority in sources.items():
        publisher = publishers.get(source, source)
        if publisher not in best or (priority, source) < best[publisher]:
            best[publisher] = (priority, source)
    return [source for _, source in sorted(best.values())]


def order(kpi: str, root: Path | None = None) -> list[str]:
    """One source for each publisher of the KPI, the first one first: ["gus_bdl", "eurostat", "world_bank_wdi"]."""
    base = _base(root)
    lines, _ = _rule(base)
    if kpi in lines:
        return list(lines[kpi])
    return _default(_sources(base, kpi), _publishers(base))


def names(kpi: str, root: Path | None = None) -> list[str]:
    """The same as names of publishers: ["GUS", "Eurostat", "World Bank"]."""
    base = _base(root)
    _, labels = _rule(base)
    publishers = _publishers(base)
    return [_label(labels, publishers.get(source, source)) for source in order(kpi, base)]


def first_series(kpi: str, series: dict[str, dict[str, float]], root: Path | None = None) -> dict[str, float | None]:
    """series: source to {period: value}. The values of the first publisher in all periods of all sources; None where
    this publisher has none. A gap is never filled from another publisher."""
    chosen = next((source for source in order(kpi, root) if series.get(source)), None)
    if chosen is None:
        return {}
    periods = sorted({period for values in series.values() for period in values})
    values = series[chosen]
    return {period: values.get(period) for period in periods}


def _faults(root: Path, kpi: str) -> list[str]:
    """The faults of one KPI: two publishers with no line, or a line that does not fit the series."""
    lines, labels = _rule(root)
    sources = _sources(root, kpi)
    publishers = _publishers(root)
    found = {publishers.get(source, source) for source in sources}
    if kpi not in lines:
        if len(found) < 2:
            return []
        return [f"{kpi}: which comes first? {', '.join(names(kpi, root))}"]
    line = lines[kpi]
    texts = [f"{kpi}: {source} gives no series" for source in line if source not in sources]
    line_publishers = [publishers.get(source, source) for source in line]
    for publisher in sorted(found - set(line_publishers)):
        texts.append(f"{kpi}: {_label(labels, publisher)} has no place")
    for publisher in sorted(set(line_publishers)):
        if line_publishers.count(publisher) > 1:
            texts.append(f"{kpi}: {_label(labels, publisher)} stands twice")
    return texts


def check_pull_request(root: Path) -> list[str]:
    """Every fault of every KPI as "<kpi>: <text>", the KPIs in the order of their names."""
    lines, _ = _rule(root)
    kpis = sorted({row["kpi_key"] for row in _rows(root, "kpi_measure")} | set(lines))
    return [text for kpi in kpis for text in _faults(root, kpi)]
