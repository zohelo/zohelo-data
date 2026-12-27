"""The names of KPIs in plain words (KPI-005)."""

from __future__ import annotations

import csv
from pathlib import Path


def plain(name: str) -> bool:
    """False for an empty name and for one that is only a code, such as "UNE_RT_M"."""
    if not name or not name.strip():
        return False
    if "_" in name:
        return False
    if " " not in name:
        if any(char.isdigit() for char in name):
            return False
        if not any(char.islower() for char in name):
            return False
    return True


def find_kpi_paths(root: Path) -> list[Path]:
    """The CSV paths of KPI seed rows."""
    seed_dir = root / "warehouse/seed_rows/kpi"
    if seed_dir.exists():
        return sorted(list(seed_dir.rglob("*.csv")))
    paths: list[Path] = []
    for path in root.rglob("*.csv"):
        if "kpi" in str(path).lower():
            paths.append(path)
    return sorted(paths)


def check_kpi_row(kpi: str, name_en: str | None, name_pl: str | None) -> list[str]:
    """Errors for the English and Polish names of a KPI."""
    errors: list[str] = []
    if not name_en or not name_en.strip():
        errors.append(f"{kpi}: no name in English")
    elif not plain(name_en):
        errors.append(f"{kpi}: the name {name_en} is only a code")

    if not name_pl or not name_pl.strip():
        errors.append(f"{kpi}: no name in Polish")
    elif not plain(name_pl):
        errors.append(f"{kpi}: the name {name_pl} is only a code")
    return errors


def check_kpi_file(path: Path) -> list[str]:
    """Errors from a KPI CSV file."""
    errors: list[str] = []
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            kpi_val = row.get("kpi") or row.get("KPI")
            if not kpi_val:
                continue
            kpi = kpi_val
            name_en = row.get("name_en") or row.get("Name_En")
            name_pl = row.get("name_pl") or row.get("Name_Pl")
            errors.extend(check_kpi_row(kpi, name_en, name_pl))
    return errors


def check_pull_request(root: Path) -> list[str]:
    """ "<kpi>: the name <name> is only a code" and "<kpi>: no name in Polish", also "in English"."""
    errors: list[str] = []
    for path in find_kpi_paths(root):
        errors.extend(check_kpi_file(path))
    return sorted(errors)
