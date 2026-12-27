"""Scenario check of SRC-021: the Sejm source also states the steps of laws.

Written by the architect before the change. What it relies on:

    ingestion/sources/sejm.yaml   names bronze.sejm_processes and bronze.sejm_acts under bronze and
                         silver.sejm_processes under silver; the tables come with LOAD-017 and CLEAN-012, a named table
                         that is not there yet stops nothing
    the new files        are named in the comment under "Extraction strategy" by their patterns: term<t>_processes,
                         term<t>_process_<number> and act_<publisher>_<year>_<number>
    the limit of rows    full_rebuild gives sejm_processes 3,200: 2,093 drafts of laws on 27 Dec 2026 (terms 9 and 10),
                         and half as much again
    docs/sources/sejm.md names the two tables and no longer lists the legislative processes under "Left out"
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from ops.proof.cases import Cases

PROVES = ["ingestion/sources/sejm.yaml", "docs/sources/sejm.md"]
ROOT = Path(__file__).resolve().parents[3]
FILE = ROOT / "ingestion/sources/sejm.yaml"
FILES = ("term<t>_processes", "term<t>_process_<number>", "act_<publisher>_<year>_<number>")


def settings() -> dict[str, Any]:
    """The settings of the source; the check of all settings must accept them."""
    run = importlib.import_module("run")
    config = run.load_config()
    faults = [text for text in run.config_problems(config) if text.startswith("sejm:")]
    return {**config["sources"]["sejm"], "faults": faults}


def stated() -> str:
    """The new files and tables; those of before stay."""
    found, text = settings(), FILE.read_text(encoding="utf-8")
    kinds = sum(name in text for name in FILES)
    new = sum(found["bronze"].count(f"bronze.{name}") for name in ("sejm_processes", "sejm_acts"))
    clean = found["silver"].count("silver.sejm_processes")
    kept = "bronze.sejm_prints" in found["bronze"] and "silver.sejm_prints" in found["silver"]
    if found["faults"] or not kept:
        return f"faults {found['faults']}, old tables {'kept' if kept else 'gone'}"
    return f"{kinds} new file kinds, {new} loaded tables, {clean} clean table"


def limit() -> str:
    """The limit of rows of the clean table."""
    return f"at most {settings()['full_rebuild'].get('sejm_processes', {}).get('rows')} rows"


def page() -> str:
    """What the page of the source says."""
    text = " ".join((ROOT / "docs/sources/sejm.md").read_text(encoding="utf-8").split())
    named = sum(f"`{name}`" in text for name in ("sejm_processes", "sejm_acts"))
    left_out = "legislative processes" in text.partition("Left out:")[2]
    return f"{named} tables named, processes {'left out' if left_out else 'loaded'}"


def main() -> int:
    """All scenarios of SRC-021."""
    cases = Cases()
    cases.same("S-SRC-021-1", "sejm", found=stated, expected="3 new file kinds, 2 loaded tables, 1 clean table")
    cases.same("S-SRC-021-1", "the limit of rows", found=limit, expected="at most 3200 rows")
    cases.same("S-SRC-021-2", "docs/sources/sejm.md", found=page, expected="2 tables named, processes loaded")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
