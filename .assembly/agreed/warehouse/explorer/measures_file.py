"""The list of all measures as one light file (EXPL-001). The explorer (EXPL-004, EXPL-005) and the interface for programs
(PUBL-010 to PUBL-013) read it."""

from typing import Any

FILE = "06_published/portal/v1/measures.json"
# The details of a measure (EXPL-002).
BLOCKS = "06_published/portal/v1/blocks/"


def measures(connection: Any) -> list[dict[str, Any]]:
    """connection is r2.catalog(). One line per measure of Gold and per published KPI, KPIs first, then by name_en:
    "id" (the KPI key, or the measure key of Gold), "kpi" (true or false), "name_en", "name_pl", "unit", "publisher" (its
    name), "subject", "frequency" ("A", "Q", "M", "W" or "D"), "areas" (levels: "country", "voivodeship", "county",
    "commune"), "firstYear", "lastYear", "ways" ("sum", "average", "last", the usual one first; how areas may be
    added up, empty when they may not), "reason" ("A rate cannot be added up." or "A state on one day cannot be added over
    time."; when it is not "", there is no total over periods), "public" (false while its terms are not settled), "table"
    ("gold.fact_labour_monthly"), "keys" (each measure key of Gold behind the line, with {"publisher", "unit", "checked":
    "2026-12-23"}; an ordinary measure has one), "block" (its file is BLOCKS + block + ".json")."""


def content(lines: list[dict[str, Any]], made: str, everyone: bool = False) -> dict[str, Any]:
    """{"made": "2026-12-27T03:42:00Z", "measures": lines}; for everyone without the lines that are not public."""


def main(now: str = "", everyone: bool = False) -> int:
    """The step explorer.measures_file: writes FILE."""
