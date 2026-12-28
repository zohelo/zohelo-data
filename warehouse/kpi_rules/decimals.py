"""The number of decimals of a KPI (KPI-005)."""

from __future__ import annotations

import csv
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parents[2] / "warehouse/seed_rows/unit_decimals"


def of_values(values: list[str]) -> int:
    """The largest number of decimals among the values as the publisher wrote them ("5.0" has 1)."""
    max_decimals = 0
    for value in values:
        if not value or not value.strip():
            continue

        try:
            normalized = value.replace(",", ".")
            float(normalized)
        except ValueError:
            continue

        if "." in normalized:
            _, decimals = normalized.rsplit(".", 1)
            max_decimals = max(max_decimals, len(decimals))
    return max_decimals


def of_unit(unit: str) -> int:
    """The number of warehouse/seed_rows/unit_decimals for the unit."""
    if not SEED_DIR.is_dir():
        raise LookupError(f"no decimals for the unit {unit}")
    for path in sorted(SEED_DIR.glob("*.csv")):
        with open(path, encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("unit_key") != unit:
                    continue
                raw = row.get("decimals")
                if isinstance(raw, str) and raw.strip().isdigit():
                    return int(raw.strip())
    raise LookupError(f"no decimals for the unit {unit}")


def decimals(values: list[str], unit: str, calculated: bool) -> int:
    """of_unit for a KPI that we calculate, else of_values."""
    if calculated:
        return of_unit(unit)
    return of_values(values)
