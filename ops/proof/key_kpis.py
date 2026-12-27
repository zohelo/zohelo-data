"""What the lists of KPIs say about one key figure, for the proofs that a figure is complete.

    from ops.proof.key_kpis import equal, first_series, lacks, not_loaded, says

    says("cpi_annual_rate", "unit", "frequency", "publisher")  -> "percent, monthly, GUS"
    first_series("cpi_annual_rate")                            -> "gus_dbw:305_739_5_1:5"
    lacks("cpi_annual_rate")                                   -> [] when the KPI is complete
    equal("cpi_annual_rate", {"2026-11": 2.4, ...})            -> "equal, 3 of 3"
    not_loaded("core_inflation")                               -> what the list of key figures says without its series

The parts of says(): unit, change ("annual change", from the name), volume (the same with "in volume"), sex ("by sex"),
frequency, publisher (the first one by warehouse/kpi_rules/first_publisher.yaml), made ("calculated from ...").
"""

from __future__ import annotations

import csv
import importlib
from pathlib import Path
import shutil
import tempfile
from typing import Any

from ops.proof.lists import write_csv

ROOT = Path(__file__).resolve().parents[2]
UNITS = {
    "pct": "percent",
    "pct_gdp": "percent of GDP",
    "balance": "balance",
    "children_per_woman": "children per woman",
    "years": "years",
}
OFTEN = {"M": "monthly", "Q": "quarterly", "A": "yearly"}
COPIED = ("kpi", "kpi_measure", "unit", "unit_decimals", "source")


def rows(name: str, root: Path = ROOT) -> list[dict[str, str]]:
    """All rows of a list kept as rows."""
    files = sorted((root / "warehouse" / "seed_rows" / name).glob("*.csv"))
    return [row for path in files for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines())]


def row(kpi: str) -> dict[str, str]:
    """The one row of a KPI in the list kpi."""
    (found,) = [row for row in rows("kpi") if row["kpi_key"] == kpi]
    return found


def series(kpi: str) -> list[dict[str, str]]:
    """The series of a KPI, the preferred one first."""
    found = [row for row in rows("kpi_measure") if row["kpi_key"] == kpi]
    return sorted(found, key=lambda row: int(row["priority"]))


def first_series(kpi: str) -> str:
    """The pattern of the preferred series."""
    return series(kpi)[0]["measure_key_pattern"]


def says(kpi: str, *parts: str) -> str:
    """The parts asked for, in words."""
    held, name = row(kpi), row(kpi)["name_en"].lower()
    change = "annual change" if name.endswith(", annual change") else "no annual change in the name"
    volume = " in volume" if "volume" in name else ", no volume in the name"
    by_sex = "by sex" in series(kpi)[0]["definition"]
    words = {
        "unit": UNITS.get(held["unit_key"], held["unit_key"]),
        "frequency": OFTEN.get(held["frequency_default"], held["frequency_default"]),
        "change": change,
        "volume": change + volume,
        "sex": "by sex" if by_sex else "not by sex",
        "made": series(kpi)[0]["definition"],
    }
    if "publisher" in parts:
        words["publisher"] = importlib.import_module("warehouse.kpi_rules.first_publisher").names(kpi)[0]
    return ", ".join(words[part] for part in parts)


def lacks(kpi: str) -> list[str]:
    """The parts the KPI does not have."""
    return list(importlib.import_module("warehouse.kpi_rules.complete").missing(kpi))


def equal(kpi: str, publisher: dict[str, float]) -> str:
    """The comparison of three values of the publisher with the same values of ours."""
    check = importlib.import_module("warehouse.quality.publisher_check")
    return str(check.compare(kpi, dict(publisher), publisher, "2026-12-27")["text"])


def way(kpi: str) -> str:
    """The dataset in which the publisher's own values are looked up, or "by hand"."""
    import yaml

    held = yaml.safe_load((ROOT / "warehouse" / "quality" / "publisher_check.yaml").read_text(encoding="utf-8"))
    return str(held[kpi]["address"]).rpartition("/")[2].partition("?")[0] if kpi in held else "by hand"


def figure(kpi: str, root: Path | None = None) -> str:
    """What the list of key figures says about the figure of this KPI."""
    states = importlib.import_module("warehouse.kpi_rules.key_figures").states(root)
    found = [str(entry["text"]) for entry in states if kpi in str(entry["text"]).replace(",", " ").split()]
    return found[0] if len(found) == 1 else f"{len(found)} entries: {found}"


def not_loaded(kpi: str) -> str:
    """The same in a copy of the lists in which the KPI has no series."""
    root = Path(tempfile.mkdtemp())
    for name in COPIED:
        shutil.copytree(ROOT / "warehouse" / "seed_rows" / name, root / "warehouse" / "seed_rows" / name)
    shutil.copytree(ROOT / "warehouse" / "seeds", root / "warehouse" / "seeds")
    shutil.copytree(ROOT / "docs" / "domains", root / "docs" / "domains")
    (root / "warehouse" / "kpi_rules").mkdir()
    for path in (ROOT / "warehouse" / "kpi_rules").iterdir():
        if path.suffix in {".yaml", ".csv"}:
            shutil.copy(path, root / "warehouse" / "kpi_rules")
    folder = root / "warehouse" / "seed_rows" / "kpi_measure"
    kept = [row for row in rows("kpi_measure", root) if row["kpi_key"] != kpi]
    shutil.rmtree(folder)
    write_csv(folder / "_shared.csv", kept)
    return reason(figure(kpi, root))


def reason(text: str) -> str:
    """ "draft: core_inflation, lacks series" as "draft, reason named: series"."""
    state, _, more = text.partition(": ")
    _, found, why = more.partition(", lacks ")
    return f"{state}, reason named: {why}" if found and why else f"{state}, no reason named"


def twins() -> list[Any]:
    """KPIs that stand twice in the list, and pairs with the same meaning."""
    keys = [row["kpi_key"] for row in rows("kpi")]
    double = sorted({key for key in keys if keys.count(key) > 1})
    faults = importlib.import_module("warehouse.kpi_rules.complete").check_pull_request(ROOT)
    return double + [fault for fault in faults if "same meaning" in fault]
