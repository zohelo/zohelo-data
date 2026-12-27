"""A KPI is complete or a draft (KPI-002)."""

from __future__ import annotations

import csv
from pathlib import Path

PARTS = tuple[str, ...](("definition_pl", "definition_en", "unit", "frequency", "subject", "series", "question"))


def _get_root(root: Path | None) -> Path:
    """The root path of the repository."""
    if root is None:
        return Path(__file__).resolve().parents[2]
    return root


def _read_file(file_path: Path) -> list[dict[str, str]]:
    """Read a CSV file into a list of dictionaries."""
    rows: list[dict[str, str]] = []
    if file_path.is_file():
        with file_path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                rows.append({k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k})
    return rows


def _read_csvs(folder_path: Path) -> list[dict[str, str]]:
    """Read all CSV files in a folder into a list of dictionaries."""
    rows: list[dict[str, str]] = []
    if folder_path.is_dir():
        for path in sorted(folder_path.glob("*.csv")):
            rows.extend(_read_file(path))
    return rows


def _get_kpi_row(kpi_key: str, root: Path | None = None) -> dict[str, str]:
    """Get the row for a specific KPI key, or raise LookupError."""
    r = _get_root(root)
    rows = _read_csvs(r / "warehouse" / "seed_rows" / "kpi")
    found = [row for row in rows if row.get("kpi_key") == kpi_key]
    if not found:
        raise LookupError(f"no KPI {kpi_key}")
    return found[0]


def _check_definition_pl(row: dict[str, str]) -> bool:
    """Check if definition_pl is present."""
    val = row.get("definition_pl", "")
    return isinstance(val, str) and bool(val.strip())


def _check_definition_en(row: dict[str, str]) -> bool:
    """Check if definition_en is present."""
    val = row.get("definition_en", "")
    return isinstance(val, str) and bool(val.strip())


def _check_unit(row: dict[str, str], root: Path) -> bool:
    """Check if unit_key is valid."""
    unit_key = row.get("unit_key", "")
    if not isinstance(unit_key, str) or not unit_key.strip():
        return False
    unit_rows = _read_csvs(root / "warehouse" / "seed_rows" / "unit")
    unit_keys = {u.get("unit_key") for u in unit_rows if isinstance(u, dict)}
    return unit_key in unit_keys


def _check_frequency(row: dict[str, str]) -> bool:
    """Check if frequency_default is valid."""
    freq = row.get("frequency_default", "")
    return isinstance(freq, str) and freq in {"A", "S", "Q", "M", "W", "D", "H"}


def _check_subject(row: dict[str, str], root: Path) -> bool:
    """Check if subgroup_key is valid."""
    subgroup = row.get("subgroup_key", "")
    if not isinstance(subgroup, str) or not subgroup.strip():
        return False
    domain_path = root / "warehouse" / "seeds" / "domain.csv"
    domain_rows = _read_file(domain_path)
    domain_keys = {d.get("domain_key") for d in domain_rows if isinstance(d, dict)}
    return subgroup in domain_keys and "." in subgroup


def _check_series(kpi_key: str, root: Path) -> bool:
    """Check if KPI has measures."""
    measure_rows = _read_csvs(root / "warehouse" / "seed_rows" / "kpi_measure")
    return any(isinstance(m, dict) and m.get("kpi_key") == kpi_key for m in measure_rows)


def _check_question(kpi_key: str, root: Path) -> bool:
    """Check if question is present and valid."""
    q_path = root / "warehouse" / "kpi_rules" / "questions.csv"
    q_rows = _read_file(q_path)
    for qr in q_rows:
        if isinstance(qr, dict) and qr.get("kpi_key") == kpi_key:
            qe = qr.get("question_en", "")
            qp = qr.get("question_pl", "")
            if isinstance(qe, str) and isinstance(qp, str) and qe.strip().endswith("?") and qp.strip().endswith("?"):
                return True
    return False


def missing(kpi: str, root: Path | None = None) -> list[str]:
    """The names of PARTS that the KPI does not have; empty when it is complete."""
    r = _get_root(root)
    row = _get_kpi_row(kpi, r)
    missing_parts: list[str] = []
    if not _check_definition_pl(row):
        missing_parts.append("definition_pl")
    if not _check_definition_en(row):
        missing_parts.append("definition_en")
    if not _check_unit(row, r):
        missing_parts.append("unit")
    if not _check_frequency(row):
        missing_parts.append("frequency")
    if not _check_subject(row, r):
        missing_parts.append("subject")
    if not _check_series(kpi, r):
        missing_parts.append("series")
    if not _check_question(kpi, r):
        missing_parts.append("question")
    return missing_parts


def drafts(root: Path | None = None) -> dict[str, list[str]]:
    """Every KPI that is not complete, with what is missing."""
    r = _get_root(root)
    kpi_rows = _read_csvs(r / "warehouse" / "seed_rows" / "kpi")
    result: dict[str, list[str]] = {}
    seen: dict[str, bool] = {}
    for row in kpi_rows:
        if isinstance(row, dict):
            k = row.get("kpi_key")
            if isinstance(k, str) and k and k not in seen:
                seen[k] = True
                miss = missing(k, r)
                if miss:
                    result[k] = miss
    return result


def _extract_kpi_keys(kpi_rows: list[dict[str, str]]) -> list[str]:
    """Extract unique KPI keys from rows."""
    keys: list[str] = []
    for r in kpi_rows:
        if isinstance(r, dict):
            k = r.get("kpi_key")
            if isinstance(k, str) and k and k not in keys:
                keys.append(k)
    return keys


def _extract_measures(measure_rows: list[dict[str, str]]) -> dict[str, set[str]]:
    """Extract measure patterns by KPI key."""
    kpi_measures: dict[str, set[str]] = {}
    for m in measure_rows:
        if not isinstance(m, dict):
            continue
        k = m.get("kpi_key")
        pat = m.get("measure_key_pattern") or m.get("measure_key")
        if not pat:
            for mk, mv in m.items():
                if mk != "kpi_key" and isinstance(mv, str) and mv:
                    pat = mv
                    break
        if isinstance(k, str) and k and isinstance(pat, str) and pat:
            kpi_measures.setdefault(k, set()).add(pat)
    return kpi_measures


def _extract_units(kpi_rows: list[dict[str, str]]) -> dict[str, str]:
    """Extract unit keys by KPI key."""
    kpi_units: dict[str, str] = {}
    for r in kpi_rows:
        if isinstance(r, dict):
            k = r.get("kpi_key")
            u = r.get("unit_key", "")
            if isinstance(k, str) and k and isinstance(u, str):
                kpi_units[k] = u
    return kpi_units


def _find_same_meaning(kpi_keys: list[str], kpi_measures: dict[str, set[str]], kpi_units: dict[str, str]) -> list[str]:
    """Find KPIs with the same meaning."""
    faults: list[str] = []
    checked_pairs: set[tuple[str, str]] = set()
    sorted_kpis = sorted(kpi_keys)
    for i, k1 in enumerate(sorted_kpis):
        if k1 not in kpi_measures:
            continue
        m1 = kpi_measures[k1]
        u1 = kpi_units.get(k1, "")
        for k2 in sorted_kpis[i + 1 :]:
            if k2 not in kpi_measures:
                continue
            m2 = kpi_measures[k2]
            u2 = kpi_units.get(k2, "")
            if m1 == m2 and u1 == u2:
                pair = (k1, k2)
                if pair not in checked_pairs:
                    checked_pairs.add(pair)
                    faults.append(f"{k1} and {k2}: same meaning")
    return faults


def _find_published_missing(kpi_keys: list[str], kpi_rows: list[dict[str, str]], root: Path) -> list[str]:
    """Find published KPIs that miss parts."""
    faults: list[str] = []
    for k in kpi_keys:
        r = next((row for row in kpi_rows if isinstance(row, dict) and row.get("kpi_key") == k), None)
        if r and isinstance(r, dict):
            status = r.get("status", "")
            if isinstance(status, str) and status.strip().lower() == "published":
                miss = missing(k, root)
                for part in miss:
                    faults.append(f"{k}: {part}")
    return faults


def check_pull_request(root: Path) -> list[str]:
    """ "<a> and <b>: same meaning" for two KPIs with the same series, unit and breakdown, and "<kpi>: <part>" for a KPI
    that is published though a part is missing. A draft is no fault."""
    kpi_rows = _read_csvs(root / "warehouse" / "seed_rows" / "kpi")
    measure_rows = _read_csvs(root / "warehouse" / "seed_rows" / "kpi_measure")
    kpi_keys = _extract_kpi_keys(kpi_rows)
    kpi_measures = _extract_measures(measure_rows)
    kpi_units = _extract_units(kpi_rows)
    faults = _find_same_meaning(kpi_keys, kpi_measures, kpi_units)
    faults.extend(_find_published_missing(kpi_keys, kpi_rows, root))
    return faults
