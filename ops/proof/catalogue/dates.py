"""Scenario check of CAT-004: three dates for every table.

Written by the architect before the code. warehouse/catalogue/entries.py (CAT-001, names in
.assembly/agreed/warehouse/catalogue/entries.py) puts "dates" into the "details" of every table:
{"data": ..., "checked": ..., "changed": ...}, made by warehouse/catalogue/dates.py. What the coder also has to know:

    stated(versions: list[str | None]) -> str
        The newest date the publisher states. "20261118T230000Z" (or 8 digits alone) is "2026-11-18"; "2026-11" and
        "2026-11-18" stay; anything else, as "1.0", and None do not count; "" when nothing is left.
    period(day: date | None, word: str) -> str
        The period that begins on this day, by the last word of the name of the fact: annual "2026", semiannual
        "2026-S2", quarterly "2026-Q4", monthly "2026-11", every other word "2026-11-01"; "" for None.
    checked(sources: list[str], health: list[dict], holds: list[dict]) -> str
        The day of the newest check of these sources. Of a source it is the newest "last_good" or "last_failed" of its
        entries in _control/health.json whose step begins with "landing."; of a source that one of the holds names in
        "sources" it is "tested" (else "since") of the hold, with ", no answer" behind it. "" without a check.
    table_dates(versions, day, word, sources, health, holds, changed: int | None) -> dict[str, str]
        "data" is stated(versions), else "newest period: " and period(day, word), else "". "changed" is the day (UTC) of
        `changed`, the timestamp_ms of the newest snapshot of the table, "" for None.

    entries() gives it: versions, the "published_version" of the rows of gold.coverage whose "source" is one of the
    sources of the table (no error without this table); day, for gold.fact_* the newest last_date of the rows of
    gold.dim_indicator that make up its sources, first among those whose frequencies hold no other letter, else None;
    the sources as in "sources"; health, the "sources" of _control/health.json; holds, every file below
    _control/state/holds/ in the bucket STORAGE_LAKEHOUSE_BUCKET_NAME, once for the whole list; both read with
    r2.storage_client(). The table meta.catalogue_entry itself has no "changed", or it would never be unchanged.
"""

from __future__ import annotations

from datetime import date
import importlib
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series
from ops.proof.small_files import bucket
from ops.proof.tables import Table, tables

PROVES = ["warehouse/catalogue/dates.py", "warehouse/catalogue/entries.py"]
FACT = "gold.fact_labour_market_monthly"
CHANGED = 1797505200000  # 17 December 2026, 11:00 UTC
HOLD = {"publisher": "B", "state": "on hold", "since": "2026-12-13", "sources": ["bb"], "tested": "2026-12-20"}


def checks(source: str, good: str, failed: str = "", step: str = "landing.inspect") -> dict[str, str]:
    """One entry of the file about the state of the sources."""
    entry = {"source": source, "step": step, "state": "good", "since": good, "last_good": good, "last_failed": failed}
    return entry | {"next_run": "", "reason": "", "run": "7"}


HEALTH = [
    checks("aa", "2026-12-26T04:00Z", step=""),
    checks("aa", "2026-12-24T12:58Z"),
    checks("aa", "2026-12-26T03:00Z", step="silver_gold.build"),
    checks("bb", "2026-11-29T12:58Z", "2026-12-13T12:58Z"),
]


def module() -> Any:
    """The program."""
    return importlib.import_module("warehouse.catalogue.dates")


def said(name: str, version: str | None = None, sources: tuple[str, ...] = ("aa",), **more: Any) -> dict[str, str]:
    """The dates of a table in the list."""
    program = importlib.import_module("warehouse.catalogue.entries")
    row = {"source_system": "aa", "measure_name": "Rate", "name_pl": "Stopa", "name_en": "Rate", "unit_key": "pct"}
    row |= {"conformed_unit_key": "pct", "is_special": False, "domain_key": "labour.employment"}
    row |= {"subject_area": "labour_market", "frequencies": "|M|", "last_date": date(2026, 11, 1)}
    later = {"frequencies": "|M|Q|", "last_date": date(2027, 1, 1)}
    held: dict[str, Any] = {
        "gold.dim_indicator": [
            row | {"measure_key": f"{source}:{n}", "source_system": source} | change
            for source in sources
            for n, change in enumerate(({}, later))
        ],
        "bronze.bb_rows": [{"a": 1}],
        "meta.catalogue_entry": [{"a": 1}],
        FACT: [{"value": 1.5}],
    }
    if version:
        held["gold.coverage"] = [
            {"source": "aa", "published_version": version},
            {"source": "zz", "published_version": "2027-01"},
        ]
    root = lists(
        {"kpi": [kpi("a")], "kpi_measure": [series("a", "aa:1")]},
        {
            f"ingestion/sources/{source}.yaml": {"source_system": source, "bronze": [f"bronze.{source}_rows"]}
            for source in ("aa", "bb")
        },
    )
    files = {"_control/health.json": {"made": "x", "sources": HEALTH}, "_control/state/holds/b.json": HOLD}
    snapshot = mock.Mock(timestamp_ms=CHANGED, summary={"total-records": "1"})
    with (
        mock.patch.object(Table, "current_snapshot", lambda _: snapshot),
        bucket(more.get("files", files)),
        tables(held) as catalog,
    ):
        found = [row for row in program.entries(catalog, root) if row["key"] == f"table:{name}"]
    return dict(json.loads(found[0]["details"])["dates"])


def words(dates: dict[str, str]) -> str:
    """The three dates in one line."""
    return ", ".join(f"{name} {dates[name]}" for name in ("data", "checked", "changed"))


def main() -> int:
    """All scenarios of CAT-004."""
    cases = Cases()
    cases.same(
        "S-CAT-004-1",
        "table fact_labour_market_monthly",
        found=lambda: words(said(FACT, "2026-11")),
        expected="data 2026-11, checked 2026-12-24, changed 2026-12-17",
    )
    cases.same(
        "S-CAT-004-1",
        "the date the publisher states",
        found=lambda: [
            module().stated(versions)
            for versions in (
                ["20261118T230000Z", None, "20251118T230000Z"],
                ["20261118"],
                ["2026-10", "2026-11-02"],
                ["1.0", "abc", None, ""],
                [],
            )
        ],
        expected=["2026-11-18", "2026-11-18", "2026-11-02", "", ""],
    )
    cases.same(
        "S-CAT-004-1",
        "a failed request is a check too, and the newest source counts",
        found=lambda: [module().checked(names, HEALTH, []) for names in (["bb"], ["aa", "bb"], ["cc"], [])],
        expected=["2026-12-13", "2026-12-24", "", ""],
    )
    cases.same(
        "S-CAT-004-1",
        "the list itself, which has no date of change, and a table without a source",
        found=lambda: said("meta.catalogue_entry"),
        expected={"data": "", "checked": "", "changed": ""},
    )
    cases.same(
        "S-CAT-004-1",
        "a table without content",
        found=lambda: module().table_dates([], None, "rows", [], [], [], None),
        expected={"data": "", "checked": "", "changed": ""},
    )
    cases.same(
        "S-CAT-004-2",
        "no date",
        found=lambda: said(FACT)["data"],
        expected="newest period: 2026-11",
    )
    cases.same(
        "S-CAT-004-2",
        "a date that cannot be read",
        found=lambda: said(FACT, "v7")["data"],
        expected="newest period: 2026-11",
    )
    cases.same(
        "S-CAT-004-2",
        "the period by the frequency of the table",
        found=lambda: (
            [
                module().period(date(2026, 11, 1), word)
                for word in ("annual", "semiannual", "quarterly", "monthly", "weekly", "daily")
            ]
            + [module().period(date(2026, 4, 1), word) for word in ("semiannual", "quarterly")]
            + [module().period(None, "monthly")]
        ),
        expected=["2026", "2026-S2", "2026-Q4", "2026-11", "2026-11-01", "2026-11-01", "2026-S1", "2026-Q2", ""],
    )
    cases.same(
        "S-CAT-004-3",
        "test on 20 Dec",
        found=lambda: "checked " + said("bronze.bb_rows")["checked"],
        expected="checked 2026-12-20, no answer",
    )
    cases.same(
        "S-CAT-004-3",
        "on hold and not yet tested",
        found=lambda: module().checked(["bb"], HEALTH, [HOLD | {"tested": ""}]),
        expected="2026-12-13, no answer",
    )
    cases.same(
        "S-CAT-004-3",
        "a fact with one source on hold and one that answers",
        found=lambda: said(FACT, sources=("aa", "bb"))["checked"],
        expected="2026-12-24",
    )
    cases.same(
        "S-CAT-004-3",
        "without the file about the state of the sources",
        found=lambda: said(FACT, files={})["checked"],
        expected="",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
