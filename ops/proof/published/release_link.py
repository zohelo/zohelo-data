"""Scenario check of PUBL-007: publishing reads the new link from release to KPI.

Written by the architect before the code. What is settled here:

- The link is gold.bridge_release_kpi with one row for each pair of release_id and kpi_key. warehouse/publish_parts/
  tables_v1.py reads it with the other tables, before the first write, and gives the rows of silver.releases on with the
  field kpi_keys made from it: the keys in the order of the alphabet with ";" between them, "" without one.
  So topics.json, calendar.json and briefs.json keep their programs.
- The old column kpi_keys of silver.releases is not read any more; the table may have it or not.
"""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.publishing import Publishing, rules, value

PROVES = ["warehouse/publish_parts/tables_v1.py"]
TODAY = date.today()
PRICE, PEOPLE = "eurostat:PRC_HICP_MINR:RCH_A", "gus_bdl:P2137:osoba"
RELEASES = [  # day from today, publisher, title, tentative, its KPIs
    (-3, "eurostat", "Inflation, the last one", False, ["hicp_annual_rate"]),
    (9, "eurostat", "Inflation and the total", False, ["hicp_annual_rate", "population_total"]),
    (12, "gus", "Population", True, ["population_total"]),
    (14, "gus", "Something else", False, []),
]
TABLES = ("06_published/v2/calendar.json", "06_published/v2/briefs.json", "06_published/v1/review/topics.json")


def values(newest: str) -> list[dict]:
    """The prices up to a month, one other KPI."""
    months = [value("inflation", PRICE, "PL", f"2026-{month:02d}", 2 + month / 10) for month in range(1, 12)]
    rest = {
        "population": PEOPLE,
        "gdp_current_prices": "eurostat:NAMA_10_GDP:CP_MEUR:B1GQ",
        "gdp_per_capita": "eurostat:NAMA_10_PC:CP_EUR_HAB:B1GQ",
        "gdp_volume_growth": "eurostat:NAMA_10_GDP:CLV_PCH_PRE:B1GQ",
        "unemployment_rate": "eurostat:UNE_RT_A:PC_ACT",
        "fx_rate": "ecb:EXR:M:PLN:EUR",
    }
    others = [value(kpi, measure, "PL", "2025", 7.0) for kpi, measure in rest.items()]
    return [row for row in months if row["period"] <= newest] + others


def fill(run: Publishing, old: str) -> None:
    """The releases, their link, and one topic. old: "right", "wrong" or "gone", the state of the old column."""
    rows = []
    for number, (days, publisher, title, tentative, keys) in enumerate(RELEASES):
        row = {"release_id": f"r{number}", "release_date": TODAY + timedelta(days), "tentative": tentative}
        row |= {"publisher": publisher, "title": title, "url": f"https://example.org/{number}"}
        rows.append(row | ({} if old == "gone" else {"kpi_keys": ";".join(keys) if old == "right" else "gini"}))
    run.tables.held["silver.releases"] = pa.Table.from_pylist(rows)
    pairs = [{"release_id": f"r{number}", "kpi_key": key} for number, row in enumerate(RELEASES) for key in row[4]]
    run.tables.held["gold.bridge_release_kpi"] = pa.Table.from_pylist(pairs[::-1])
    kind = run.tables.held["gold.topic_rank"].schema
    rank = {"topic_key": "inflation", "period": "day", "rank": 1, "score": 2.0, "trend": "up", "window_to": TODAY}
    run.tables.held["gold.topic_rank"] = pa.Table.from_pylist([rank], kind)


def published(old: str) -> dict[str, Any]:
    """The three files after a run with a new month of prices."""
    with rules(), Publishing(values("2026-10")) as run:
        fill(run, old)
        ended = run.start()
        run.fill(values("2026-11"))
        fill(run, old)
        ended = ended or run.start()
        return {"ended": ended} | {key: run.json(key) for key in TABLES}


def short(files: dict[str, Any]) -> dict[str, Any]:
    """What the three files say about the releases of the sample."""
    calendar, briefs, topics = (files[key] for key in TABLES)
    ours = [row for row in calendar["releases"] if (row["url"] or "").startswith("https://example.org/")]
    topic = topics["periods"]["day"]["topics"][0]["next_release"]
    return {
        "calendar": [[row["title_en"], row["kpi_keys"]] for row in ours],
        "briefs": [[row["kpi_key"], row["released_at_source"]] for row in briefs["briefs"]],
        "topic": topic["title_en"],
    }


GOOD = {
    "calendar": [
        ["Inflation and the total", ["hicp_annual_rate", "population_total"]],
        ["Population", ["population_total"]],
    ],
    "briefs": [["hicp_annual_rate", "calendar"]],
    "topic": "Inflation and the total",
}


def still(held: Any) -> Any:
    """The content without the times of the run."""
    if isinstance(held, dict):
        return {name: still(part) for name, part in held.items() if name not in ("generated_at", "detected_at")}
    return [still(part) for part in held] if isinstance(held, list) else held


def same() -> str:
    """The sample with the old column as it is today, and without it."""
    before, after = published("right"), published("gone")
    if short(after) != GOOD:
        return json.dumps(short(after))
    return f"{sum(still(before[key]) != still(after[key]) for key in TABLES)} differences"


def matches() -> str:
    """The old column names another KPI than the link; how often does that one come out?"""
    files = published("wrong")
    calendar = files[TABLES[0]]["releases"]
    ours = [row for row in calendar if (row["url"] or "").startswith("https://example.org/")]
    return f"{sum('gini' in row['kpi_keys'] for row in ours)} matches" if ours else "no release in the calendar"


def main() -> int:
    """All cases."""
    cases = Cases()
    cases.same("S-PUBL-007-1", "sample calendar", found=same, expected="0 differences")
    cases.same("S-PUBL-007-2", "kpi_keys of releases", found=matches, expected="0 matches")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
