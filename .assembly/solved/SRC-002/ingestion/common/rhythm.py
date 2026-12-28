"""Rhythm and silence checks for approved sources, and the proposal of both values from the dates of their files."""

from __future__ import annotations

import argparse
from datetime import date, datetime
import itertools
import json
from pathlib import Path
import statistics
from typing import Any

import yaml

from ingestion.common import r2, register

ROOT = Path(__file__).resolve().parents[2]
LINES = Path("ingestion") / "common" / "rhythm.yaml"  # relative to the repository root
MIN_DATES = 3  # fewer distinct dates than this are not measured
SILENCE_FACTOR = 1.5  # the silence is this many middle gaps ...
SILENCE_STEP = 5  # ... rounded down to whole steps of this many days

RHYTHMS: dict[str, tuple[int, str]] = {
    "daily": (1, "a day"),
    "weekly": (7, "a week"),
    "monthly": (31, "a month"),
    "quarterly": (92, "a quarter"),
    "half-yearly": (184, "half a year"),
    "yearly": (366, "a year"),
    "five-yearly": (1827, "five years"),
    "irregular": (1, ""),
}


def check(entry: dict[str, Any]) -> list[str]:
    """Return list of error messages for an approved register entry."""
    errors: list[str] = []
    releases = entry.get("releases")
    if not isinstance(releases, str) or releases not in RHYTHMS:
        errors.append("releases")
    silence = entry.get("longest_silence_days")
    if not isinstance(silence, int) or silence < 1:
        errors.append("longest_silence_days")
        return errors
    if isinstance(releases, str) and releases in RHYTHMS:
        min_days, label = RHYTHMS[releases]
        if silence < min_days:
            errors.append(f"{silence} days is shorter than {label}")
    return errors


def state(entry: dict[str, Any]) -> dict[str, Any]:
    """Extract state mapping from a valid entry."""
    releases: str = entry["releases"]
    silence: int = entry["longest_silence_days"]
    return {"releases": releases, "silence": silence}


def lines(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    """The entries of rhythm.yaml by id; a folder without the file has none."""
    file = root / LINES
    if not file.exists():
        return {}
    return yaml.safe_load(file.read_text(encoding="utf-8")) or {}


def check_pull_request(root: Path = ROOT) -> list[str]:
    """The faults of all approved entries, as "<id>: <fault>"; none while rhythm.yaml has no line."""
    if not lines(root):
        return []
    faults: list[str] = []
    for entry in register.entries(root):
        if str(entry.get("status")) != "approved":
            continue
        ident = str(entry.get("id", ""))
        faults.extend(f"{ident}: {fault}" for fault in check(entry))
    return faults


def dates_from_file(file: Path) -> dict[str, list[date]]:
    """The dates by entry id from a JSON file such as {"PLS-001": ["2026-01-01", "2026-01-30"]}."""
    raw = json.loads(file.read_text(encoding="utf-8"))
    return {ident: [date.fromisoformat(day) for day in days] for ident, days in raw.items()}


def landed_days(client: Any, entry: dict[str, Any]) -> list[date]:
    """The days of "ingested" of every Landing file of the entry's source system; none without a source."""
    source = entry.get("source_system")
    if not isinstance(source, str):
        return []
    bucket = r2.req("STORAGE_LANDING_BUCKET_NAME")
    stamps: set[str] = set()
    for item in r2.landing_objects(client, bucket, source).values():
        for path in item.get("snapshot_paths") or [item]:
            stamp = path.get("ingested")
            if isinstance(stamp, str) and stamp:
                stamps.add(stamp)
    return [datetime.strptime(stamp[:8], "%Y%m%d").date() for stamp in stamps]


def gaps_of(days: list[date]) -> list[int]:
    """The gaps in days between the distinct dates, oldest first."""
    ordered = sorted(set(days))
    return [(later - earlier).days for earlier, later in itertools.pairwise(ordered)]


def rhythm_for(middle: float) -> str:
    """The first rhythm, from short to long, whose days reach the middle gap; "irregular" beyond all of them."""
    for name, (days, _) in RHYTHMS.items():
        if days >= middle:
            return name
    return "irregular"


def silence_days(gaps: list[int], middle: float, rhythm_days: int) -> int:
    """One and a half middle gaps rounded down to whole steps, never below the longest gap or the rhythm."""
    rounded = int(SILENCE_FACTOR * middle) // SILENCE_STEP * SILENCE_STEP
    return max(rounded, max(gaps), rhythm_days)


def propose_line(ident: str, days: list[date], entry: dict[str, Any]) -> str:
    """The line of rhythm.yaml for one approved entry, or a comment saying why it is not measured."""
    count = len(set(days))
    if count < MIN_DATES:
        updates = entry.get("updates")
        noun = "date" if count == 1 else "dates"
        tail = f". {updates}" if isinstance(updates, str) else ""
        return f"# {ident}: not measured, {count} {noun}{tail}"
    gaps = gaps_of(days)
    middle = statistics.median(gaps)
    releases = rhythm_for(middle)
    value = silence_days(gaps, middle, RHYTHMS[releases][0])
    return f"{ident}: {{releases: {releases}, longest_silence_days: {value}}}"


def propose(root: Path, dates_file: Path | None) -> list[str]:
    """One line per approved entry, in register order; the dates come from the file or from Landing."""
    known = dates_from_file(dates_file) if dates_file is not None else None
    client = r2.s3() if known is None else None
    proposed: list[str] = []
    for entry in register.entries(root):
        if str(entry.get("status")) != "approved":
            continue
        ident = str(entry.get("id", ""))
        days = known.get(ident, []) if known is not None else landed_days(client, entry)
        proposed.append(propose_line(ident, days, entry))
    return proposed


def main(argv: list[str] | None = None) -> int:
    """Read the options; --propose prints one line per approved entry."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--propose", action="store_true", help="propose the rhythm of each approved entry")
    parser.add_argument("--dates", type=Path, help="JSON file of dates by entry id, instead of Landing")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    args = parser.parse_args(argv)
    if not args.propose:
        parser.error("give --propose")
    for line in propose(args.root, args.dates):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
