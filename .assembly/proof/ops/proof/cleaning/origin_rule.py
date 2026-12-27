"""Scenario check of CLEAN-003: every clean row names its original file, part 1.

Written by the architect before the code. The names and the words are agreed in
.assembly/agreed/warehouse/clean_rules/origin_rule.py and .assembly/agreed/warehouse/macros/rules/cleaning/origin.sql.
What it relies on:

    OPER-030   the build of a table by dbt asks every macro before_replace__<name> and ends with the reasons
    receipts   docs/landing.md; the archive has the names of archive_key in ingestion/common/r2.py
"""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
import importlib
from pathlib import Path
import tempfile
from typing import Any

import duckdb

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.models import Models, once
from ops.proof.store import BUCKETS, Store

PROVES = ["warehouse/clean_rules/origin_rule.py", "warehouse/macros/rules/cleaning/origin.sql"]
ROOT = Path(__file__).resolve().parents[3]
MACRO = "macros/rules/cleaning/origin.sql"
FOUR = ["eurostat_codes", "nfz_contracts_providers", "nfz_waiting_times_providers", "ulc_airports_airports"]
TODAY = "4 tables listed: eurostat_codes, nfz_contracts_providers, nfz_waiting_times_providers, ulc_airports_airports"
WITHOUT = "select '{0}' as version, {1} as value"
WITH = WITHOUT + ", 'ab' as raw_sha256"
SOURCE = "nbp_interest_rates"
BODY = b"<stopy_procentowe/>"


def rule() -> Any:
    """The rule for files and for the store."""
    return importlib.import_module("warehouse.clean_rules.origin_rule")


def build(store: Store) -> Callable[[str], str]:
    """Builds the tables twice, the second time with the rule; gives how each ended."""
    old = {"silver/eurostat_codes.sql": WITHOUT, "silver/nbp_policy_rates.sql": WITH, "silver/gains.sql": WITHOUT}
    old |= {"gold/y.sql": WITHOUT}
    new = {"silver/eurostat_codes.sql": WITHOUT, "silver/nbp_policy_rates.sql": WITHOUT, "silver/gains.sql": WITH}
    new |= {"silver/x.sql": WITHOUT, "silver/x_good.sql": WITH, "gold/y.sql": WITHOUT, "gold/y_new.sql": WITHOUT}
    with Models({k: v.format("old", 1) for k, v in old.items()}) as project:
        project.build()  # the tables of today were made without the rule
        project.write(MACRO, (ROOT / "warehouse" / MACRO).read_text(encoding="utf-8"))
        for name, text in new.items():
            project.write(f"models/{name}", text.format("new", 2))
        printed = project.build(fails=True)

    def end(name: str) -> str:
        table = f"{'gold' if name.startswith('y') else 'silver'}.{name}"
        kept = store.rows(table)[0]["version"] if store.exists(table) else "no"
        reason = Models.why(printed, name)
        return f"{kept} table" + (f", failed: {reason}" if reason else "")

    return end


def silver(*without: str) -> list[str]:
    """What is listed for a store with these tables without the column and three others."""
    with duckdb.connect() as db:
        db.execute("create schema silver; create schema gold; create table gold.y as select 1 as a")
        for name in ("gtfs_gdansk_stops", "nbp_policy_rates"):
            db.execute(f"create table silver.{name} as {WITH.format('new', 1)}")
        for name in without:
            db.execute(f"create table silver.{name} as {WITHOUT.format('new', 1)}")
        return list(rule().after_build(db))


def today() -> str:
    """The list for a store with the four tables."""
    texts = silver(*reversed(FOUR))
    if texts != [f"4 tables without raw_sha256: {', '.join(FOUR)}"]:
        return str(texts)
    return f"4 tables listed: {texts[0].partition(': ')[2]}"


def original(*, archived: bool = True, known: bool = True, again: bool = False) -> str:
    """The place that is found for the value of a row, with the value itself cut short."""
    digest = sha256(BODY).hexdigest()
    with Files() as files:
        key = files.land(SOURCE, "rates_archive", BODY, ingested="20261224T060000Z", extension="xml")
        if again:
            files.land(SOURCE, "rates", BODY, ingested="20261226T060000Z", extension="xml")
        if archived:
            place = f"05_archive/{SOURCE}/raw/{digest}.zst"
            files.files.copy_object(Bucket=BUCKETS[0], Key=place, CopySource=f"{BUCKETS[0]}/{key}")
            files.files.delete_object(Bucket=BUCKETS[0], Key=key)
        found = rule().original(SOURCE, digest if known else "0" * 64)
    return found.replace(f"raw/{digest}.zst", "...")


def listed_and_replaced(end: str) -> str:
    """One of the four is replaced as today, and the list still names it."""
    texts = silver("eurostat_codes")
    listed = "listed" if texts == ["1 tables without raw_sha256: eurostat_codes"] else f"list {texts}"
    return f"{'replaced' if end == 'new table' else end}, {listed}"


def part(table: str, *, column: bool) -> str:
    """The answer about the part of one file."""
    with tempfile.TemporaryDirectory() as home:
        new = Path(home) / "new.parquet"
        duckdb.sql((WITH if column else WITHOUT).format("new", 1)).write_parquet(str(new))
        return rule().before_replace(table, new, [new])


def main() -> int:
    """All scenarios of CLEAN-003."""
    cases = Cases()
    with Store() as store:
        built = once(lambda: build(store))
        cases.same(
            "S-CLEAN-003-1",
            "silver.x, no raw_sha256",
            found=lambda: built()("x").removeprefix("no table, "),
            expected="failed: silver.x has no raw_sha256",
        )
        cases.same("S-CLEAN-003-1", "with the column", found=lambda: built()("x_good"), expected="new table")
        cases.same(
            "S-CLEAN-003-1",
            "tables of gold",
            found=lambda: f"{built()('y')}, {built()('y_new')}",
            expected="new table, new table",
        )
        cases.same(
            "S-CLEAN-003-4",
            "eurostat_codes",
            found=lambda: listed_and_replaced(built()("eurostat_codes")),
            expected="replaced, listed",
        )
        cases.same("S-CLEAN-003-4", "a table that gets it", found=lambda: built()("gains"), expected="new table")
        cases.same(
            "S-CLEAN-003-5",
            "silver.nbp_policy_rates without raw_sha256",
            found=lambda: built()("nbp_policy_rates").replace(
                ", failed: silver.nbp_policy_rates has no raw_sha256", " kept"
            ),
            expected="old table kept",
        )
    cases.same("S-CLEAN-003-2", "today", found=today, expected=TODAY)
    cases.same(
        "S-CLEAN-003-2",
        "gtfs_gdansk_stops, column from a macro",
        found=lambda: "not listed" if silver() == [] else str(silver()),
        expected="not listed",
    )
    for words, more, expected in (
        ("raw_sha256 9f2c...", {}, "05_archive/nbp_interest_rates/... 2026-12-24"),
        ("loaded twice", {"again": True}, "05_archive/nbp_interest_rates/... 2026-12-26"),
        ("no receipt", {"known": False}, "not found"),
        (
            "not in the archive yet",
            {"archived": False},
            f"01_landing/{SOURCE}/snapshot/data/rates_archive/20260101T000000Z__20261224T060000Z.xml 2026-12-24",
        ),
    ):
        cases.same("S-CLEAN-003-3", words, found=lambda more=more: original(**more), expected=expected)
    for table, column, expected in (
        ("silver.dbw_observations", False, "no: silver.dbw_observations has no raw_sha256"),
        ("silver.dbw_observations", True, "yes"),
        ("gold.fact_population_annual", False, "yes"),
    ):
        words = f"a part of {table}, {'with' if column else 'without'} the column"
        cases.same("S-CLEAN-003-5", words, found=lambda t=table, c=column: part(t, column=c), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
