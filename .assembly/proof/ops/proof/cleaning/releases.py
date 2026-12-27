"""Scenario check of CLEAN-007: the clean table of releases knows no KPIs any more.

Written by the architect before the code. It fills bronze.release_calendar_items in the temporary store and builds
silver.releases. What it relies on:

    the columns     those of today in their order, without kpi_keys
    what is read    only bronze.release_calendar_items; the lists release_kpi and kpi_v2_map are not needed any more, so
                    the store of this check does not have them
    the readers     topics_json of publishing and the calendar (PUBL-007) read gold.bridge_release_kpi. The field
                    kpi_keys of the published files calendar.json and topics.json stays; it is not this column
"""

from __future__ import annotations

import ast
from hashlib import md5
from pathlib import Path
import re
from typing import Any

from ops.proof.cases import Cases
from ops.proof.models import once
from ops.proof.store import Store

PROVES = [
    "warehouse/models/silver/release_calendars/releases.sql",
    "warehouse/models/silver/release_calendars/_release_calendars.yml",
]
WAREHOUSE = Path(__file__).resolve().parents[3] / "warehouse"
PRICES = "Wskaźniki cen towarów i usług konsumpcyjnych"
COLUMNS = [
    "release_id",
    "publisher",
    "release_date",
    "release_time",
    "title",
    "url",
    "reference_period",
    "dataset_codes",
    "tentative",
    "raw_sha256",
]


def item(publisher: str, day: str, title: str, codes: str = "", *, tentative: str = "false", file: str = "a") -> Any:
    """One release as the calendar of a publisher gives it; a later letter of the file is a later download."""
    return {
        "publisher": publisher,
        "release_date": day,
        "release_time": "10:00",
        "title": title,
        "url": f"https://example.org/{file}",
        "reference_period": "2026-11",
        "dataset_codes": codes,
        "tentative": tentative,
        "raw_sha256": file * 64,
        "ingested_at": f"2026-12-{ord(file) - 96:02d}T00:00:00Z",
    }


ITEMS = [
    item("gus", "2026-12-15", PRICES),
    item("gus", "2026-12-15", PRICES, file="b", tentative="true"),
    item("eurostat", "2026-12-16", "Industrial production", "STS_INPR_M"),
    item("ecb", "2026-12-20", "Governing Council", file="b"),
]


def expected() -> list[list[str]]:
    """The rows as they were before, without the column of the KPIs."""
    rows = []
    for row in ITEMS[1:]:
        name = md5(f"{row['publisher']}|{row['release_date']}|{row['title']}".encode()).hexdigest()
        made = row | {"release_id": name, "tentative": row["tentative"] == "true"}
        rows.append([str(made[column]) for column in COLUMNS])
    return sorted(rows)


def compared(rows: list[dict[str, Any]]) -> str:
    """The table beside that of before."""
    names = list(rows[0])
    if "kpi_keys" in names or set(names) != set(COLUMNS):
        return f"columns {', '.join(names)}"
    found = sorted([str(row[column]) for column in COLUMNS] for row in rows)
    return "same rows, 1 column fewer" if found == expected() else f"other rows: {found}"


def in_python(path: Path) -> list[str]:
    """The places of a program that read the old column: a query of the table, or a loop over its rows."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        text = node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""
        if "kpi_keys" in text and re.search(r"\b(from|join)\s+(silver\.)?releases\b", text, re.IGNORECASE):
            found.append(f"{path.name}:{node.lineno}")
        if isinstance(node, ast.For) and "silver" in ast.unparse(node.iter):
            for part in ast.walk(node):
                if isinstance(part, ast.Subscript) and ast.unparse(part) == f"{ast.unparse(node.target)}['kpi_keys']":
                    found.append(f"{path.name}:{part.lineno}")
    return found


def matches() -> str:
    """All programs, models and descriptions that still know the old column."""
    found = [place for path in sorted(WAREHOUSE.rglob("*.py")) for place in in_python(path)]
    for path in sorted([*(WAREHOUSE / "models").rglob("*.sql"), *(WAREHOUSE / "tests").glob("*.sql")]):
        text = re.sub(r"\{#.*?#\}|--[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
        own = path.parent.name == "release_calendars"
        if "kpi_keys" in text and (own or re.search(r"ref\(\s*['\"]releases['\"]\s*\)", text)):
            found.append(path.name)
    described = WAREHOUSE / PROVES[1].removeprefix("warehouse/")
    found += [described.name] if "kpi_keys" in described.read_text(encoding="utf-8") else []
    return f"{len(found)} matches" + "".join(f", {place}" for place in found)


def main() -> int:
    """All scenarios of CLEAN-007."""
    cases = Cases()
    with Store() as store:

        def build() -> list[dict[str, Any]]:
            store.put("bronze.release_calendar_items", ITEMS)
            store.build("releases")
            return store.rows("silver.releases")

        rows = once(build)
        cases.same("S-CLEAN-007-1", "releases", found=lambda: compared(rows()), expected="same rows, 1 column fewer")
    cases.same("S-CLEAN-007-2", "kpi_keys of releases", found=matches, expected="0 matches")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
