"""Scenario check of CLEAN-003: every clean row names its original file, part 1.

Written by the architect before the code. The names and the words are agreed in
.assembly/agreed/warehouse/clean_rules/origin_rule.py and .assembly/agreed/warehouse/macros/rules/cleaning/origin.sql.
What it relies on:

    OPER-030   the build of a table by dbt asks every macro before_replace__<name> and ends with the reasons
    receipts   docs/landing.md; the archive has the names of archive_key in ingestion/common/r2.py
"""

from __future__ import annotations

from collections.abc import Callable
import importlib
from pathlib import Path
from typing import Any

import duckdb

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/clean_rules/origin_rule.py", "warehouse/macros/rules/cleaning/origin.sql"]
ROOT = Path(__file__).resolve().parents[3]
MACRO = "macros/rules/cleaning/origin.sql"
FOUR = ["eurostat_codes", "nfz_contracts_providers", "nfz_waiting_times_providers", "ulc_airports_airports"]
TODAY = "4 tables listed: eurostat_codes, nfz_contracts_providers, nfz_waiting_times_providers, ulc_airports_airports"
WITHOUT = "select '{0}' as version, {1} as value"
WITH = WITHOUT + ", 'ab' as raw_sha256"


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
    cases.same("S-CLEAN-003-2", "today", found=today, expected=TODAY)
    cases.same(
        "S-CLEAN-003-2",
        "gtfs_gdansk_stops, column from a macro",
        found=lambda: "not listed" if silver() == [] else str(silver()),
        expected="not listed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
