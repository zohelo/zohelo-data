"""Scenario check of SRC-008: the Sejm source also states the votes of members.

Written by the architect before the change. What it relies on:

    ingestion/sources/sejm.yaml   names bronze.sejm_member_votes under bronze and silver.sejm_member_votes under silver;
                         the tables come with LOAD-007 and CLEAN-008, a named table that is not there yet stops nothing
    the new files        are named in the comment under "Extraction strategy" by their pattern,
                         term<t>_member_votes_<sitting>_<number>
    the speed            requests_per_second: 0.5, the pause of 2 seconds of today (the line is known since OPER-038)
    the limit of rows    full_rebuild gives sejm_member_votes 10,300,000: 14,856 votes on 26 Nov 2026 with 460 members
                         are 6.8 million rows, and half as much again
    the reason           stands in ops/access/persons.yaml (ACCESS-003) as persons_reason; docs/sources/sejm.md repeats
                         no reason but names the votes of members and no longer lists them under "Left out"
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import yaml

from ops.proof.cases import Cases

PROVES = ["ingestion/sources/sejm.yaml", "docs/sources/sejm.md"]
ROOT = Path(__file__).resolve().parents[3]
FILE = ROOT / "ingestion/sources/sejm.yaml"
REASONS = ROOT / "ops/access/persons.yaml"


def settings() -> dict[str, Any]:
    """The settings of the source; the check of all settings must accept them."""
    run = importlib.import_module("run")
    config = run.load_config()
    faults = [text for text in run.config_problems(config) if text.startswith("sejm:")]
    return {**config["sources"]["sejm"], "faults": faults}


def stated() -> str:
    """The new files and the new table."""
    found, text = settings(), FILE.read_text(encoding="utf-8")
    kinds = int("term<t>_member_votes_<sitting>_<number>" in text)
    new = found["bronze"].count("bronze.sejm_member_votes")
    clean = found["silver"].count("silver.sejm_member_votes")
    kept = "bronze.sejm_votings" in found["bronze"] and "silver.sejm_votings" in found["silver"]
    if found["faults"] or clean != 1 or not kept:
        return f"faults {found['faults']}, clean table {clean}"
    return f"{kinds} new file kind, {new} new table"


def speed() -> str:
    """The speed and the limit of rows."""
    found = settings()
    rows = found["full_rebuild"].get("sejm_member_votes", {}).get("rows")
    return f"{found.get('requests_per_second')} a second, at most {rows} rows"


def reason() -> str:
    """Why names may be held."""
    page = " ".join((ROOT / "docs/sources/sejm.md").read_text(encoding="utf-8").split())
    left_out = page.partition("Left out:")[2]
    if "sejm_member_votes" not in page or "individual MPs' votes" in left_out:
        return "the page does not name the votes of members"
    if not REASONS.exists():
        return "no settings about persons"
    text = yaml.safe_load(REASONS.read_text(encoding="utf-8")).get("sejm", {}).get("persons_reason", "")
    return "reason present" if "public office" in text else f"reason: {text}"


def main() -> int:
    """All scenarios of SRC-008."""
    cases = Cases()
    cases.same("S-SRC-008-1", "sejm", found=stated, expected="1 new file kind, 1 new table")
    cases.same("S-SRC-008-1", "the speed", found=speed, expected="0.5 a second, at most 10300000 rows")
    cases.same("S-SRC-008-2", "persons", found=reason, expected="reason present")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
