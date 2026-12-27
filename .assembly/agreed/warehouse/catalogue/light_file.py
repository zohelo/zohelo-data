"""The list as one light file for the screens (CAT-005). The pages of a source (PORT-005), of a table (PORT-018), the
search (CAT-006) and the table of the explorer read it through the server of the portal."""

from typing import Any

FILE = "06_published/portal/v1/catalogue.json"


def light_file(entries: list[dict[str, Any]], steps: list[tuple[str, str]], made: str) -> dict[str, Any]:
    """{"made": "2026-12-27T03:42:00Z", "entries": [...], "steps": [["silver.x", "gold.y"], ...]}. steps: what is made
    from what, (from, to) with the names of links.py. A name that has no content is left out of its entry.

    Every entry: "kind" ("source", "table", "column", "dimension", "measure" or "kpi"), "name", "name_en", "name_pl",
    "description", "state" ("good", "late", "failed", "on hold", "waiting", "ended"), and where they apply "unit",
    "subject", "publisher" (its name), "link" (page of the publisher), "terms" (one sentence), "terms_link".

    source: "name" as in the register ("nbp_interest_rates"); "freshness": {"released": "weekly", "newest":
      "2026-12-19", "late_after_days": 21, "next_run": "2026-12-28T01:10:00Z"}.
    table: "name" with its layer ("gold.fact_prices_monthly"); "row": what one row is ("one value per indicator, area,
      month and source"); "rows": the number of rows; "sources": the names of its sources; "dates": {"data", "checked",
      "changed"} (CAT-004); "checks": {"passed": 14, "run": time, "failed": [{"name": "fact_grain", "text": "3 values
      twice", "since": "2026-12-26"}]};
      "reads" (from CAT-009 on): a sentence for the page, "0 reads in 90 days".
    column: "name" ("gold.fact_prices_monthly.value"), "table" ("gold.fact_prices_monthly"), "type" ("text", "number",
      "date", "time", "yes or no"), "empty": the share of empty values, 0 to 1. The columns stand in their order.
    kpi: "sources", the names of its sources; "status"; "reads" (from CAT-009 on): "7 reads in 90 days: explorer 5, program
      2; files: not counted"."""
