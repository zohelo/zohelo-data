"""Scenario check of KPI-015: which KPIs a release brings is a table of its own.

Written by the architect before the code. warehouse/models/gold/kpi/bridge_release_kpi.sql gives gold.bridge_release_kpi
with two columns, release_id and kpi_key, one row for each pair. It reads silver.releases and the lists release_kpi (by
title) and kpi_v2_map (Eurostat, by dataset code) with the same two rules as warehouse/models/silver/release_calendars/
releases.sql, and never the old column kpi_keys. releases.sql stays as it is until CLEAN-007 takes that column away;
this check does not read it either, so that it holds before and after.

Beside it _bridge_release_kpi.yml holds the description, "config: {meta: {table_type: bridge, rows_at_most: 100000}}",
not_null for both columns and unique for "release_id || '|' || kpi_key". No test that points to the list kpi: the keys
are those of release_kpi and kpi_v2_map.
"""

from __future__ import annotations

import csv
from pathlib import Path
import re
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["warehouse/models/gold/kpi/bridge_release_kpi.sql", "warehouse/models/gold/kpi/_bridge_release_kpi.yml"]
ROOT = Path(__file__).resolve().parents[3]
MODEL = ROOT / "warehouse/models/gold/kpi/bridge_release_kpi.sql"
PRICES = "Wskaźniki cen towarów i usług konsumpcyjnych"
WAGES = "Przeciętne zatrudnienie i wynagrodzenie w sektorze przedsiębiorstw"
RELEASES = (
    ("gus", "2026-12-15", f"{PRICES} w listopadzie 2026 r.", ""),
    ("gus", "2026-12-18", f"{WAGES} w listopadzie 2026 r.", ""),
    ("gus", "2026-12-19", "Obroty na targowiskach", ""),
    ("eurostat", "2026-12-16", "Industrial production in the euro area", "STS_INPR_M,STS_INPR_Q"),
    ("eurostat", "2026-12-17", "Young people without work", "UNE_RT_M"),
    ("ecb", "2026-12-20", "Industrial production in the euro area", "STS_INPR_M"),
)
OLD = (  # the KPIs of each release as the old column has them
    ["cpi_annual_rate"],
    ["avg_wage", "employment_enterprise"],
    [],
    ["industrial_production"],
    ["youth_unemployment"],
    [],
)
NAMES = "releases bridge_release_kpi"
LISTS = {"release_kpi": "warehouse/seeds/release_kpi.csv", "kpi_v2_map": "warehouse/seed_rows/kpi_v2_map/*.csv"}


def item(publisher: str, day: str, title: str, codes: str, taken: str = "2026-12-01T00:00:00Z") -> dict[str, Any]:
    """One release as the calendar of the publisher gives it."""
    row = {"publisher": publisher, "release_date": day, "release_time": "10:00", "title": title, "dataset_codes": codes}
    more = {"url": "https://example.org", "reference_period": "", "tentative": "false", "raw_sha256": "a"}
    return row | more | {"ingested_at": taken}


def put_lists(store: Store) -> None:
    """The two lists as they are, in both groups in which a list may stand."""
    for name, files in LISTS.items():
        rows = [row for path in sorted(ROOT.glob(files)) for row in csv.DictReader(path.open(encoding="utf-8"))]
        for group in ("gold", "meta"):
            store.put(f"{group}.{name}", rows)


def keys(store: Store) -> dict[str, list[str]]:
    """The KPIs of every release in the new table, by the title of the release."""
    title = {r["release_id"]: f"{r['publisher']}: {r['title']}" for r in store.rows("silver.releases")}
    found: dict[str, list[str]] = {name: [] for name in title.values()}
    for row in store.rows("gold.bridge_release_kpi"):
        found[title[row["release_id"]]].append(row["kpi_key"])
    return {name: sorted(held) for name, held in found.items()}


def in_words(found: list[str]) -> str:
    """The rows of one release."""
    return f"{len(found)} row{'' if len(found) == 1 else 's'}: {', '.join(found) or 'none'}"


def differences(store: Store) -> str:
    """The new table against what the old column says about the same releases."""
    new = keys(store)
    wrong = [
        f"{publisher}: {title}"
        for (publisher, _, title, _), said in zip(RELEASES, OLD, strict=True)
        if new[f"{publisher}: {title}"] != said
    ]
    return f"{len(wrong)} differences"


def described() -> Any:
    """What the description file says."""
    body = yaml.safe_load(MODEL.with_name("_bridge_release_kpi.yml").read_text(encoding="utf-8"))
    model = body["models"][0]
    meta = model["config"]["meta"]
    return model["name"], meta["table_type"], meta["rows_at_most"], [column["name"] for column in model["columns"]]


def main() -> int:
    """All scenarios of KPI-015."""
    cases = Cases()
    with Store() as store:
        store.put("bronze.release_calendar_items", [item(*release) for release in RELEASES])
        put_lists(store)

        def prices() -> str:
            store.build(NAMES)
            return in_words(keys(store)[f"gus: {RELEASES[0][2]}"])

        cases.same("S-KPI-015-1", f'GUS, "{PRICES}"', found=prices, expected="1 row: cpi_annual_rate")
        cases.same(
            "S-KPI-015-1",
            "a release with two KPIs and one with none",
            found=lambda: [in_words(keys(store)[f"gus: {RELEASES[n][2]}"]) for n in (1, 2)],
            expected=["2 rows: avg_wage, employment_enterprise", "0 rows: none"],
        )
        cases.same(
            "S-KPI-015-1",
            "by the dataset code, for Eurostat only, and once when the title says the same",
            found=lambda: [keys(store)[f"{publisher}: {title}"] for publisher, _, title, _ in RELEASES[3:]],
            expected=[["industrial_production"], ["youth_unemployment"], []],
        )
        cases.same("S-KPI-015-2", "all releases", found=lambda: differences(store), expected="0 differences")
    cases.same(
        "S-KPI-015-2",
        "the old column is not read",
        found=lambda: "kpi_keys" in re.sub(r"\{#.*?#\}|--[^\n]*", "", MODEL.read_text(encoding="utf-8"), flags=re.S),
        expected=False,
    )
    cases.same(
        "S-KPI-015-2",
        "the description",
        found=described,
        expected=("bridge_release_kpi", "bridge", 100000, ["release_id", "kpi_key"]),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
