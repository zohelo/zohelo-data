"""Scenario check of CLEAN-014: every clean row names its original file, part 1.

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
import tempfile
from typing import Any

import duckdb

from ops.proof.cases import Cases
from ops.proof.models import Models, once
from ops.proof.store import Store

PROVES = ["warehouse/clean_rules/origin_rule.py", "warehouse/macros/rules/cleaning/origin.sql"]
ROOT = Path(__file__).resolve().parents[3]
MACRO = "macros/rules/cleaning/origin.sql"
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


def part(table: str, *, column: bool) -> str:
    """The answer about the part of one file."""
    with tempfile.TemporaryDirectory() as home:
        new = Path(home) / "new.parquet"
        duckdb.sql((WITH if column else WITHOUT).format("new", 1)).write_parquet(str(new))
        return rule().before_replace(table, new, [new])


def main() -> int:
    """All scenarios of CLEAN-014."""
    cases = Cases()
    with Store() as store:
        built = once(lambda: build(store))
        cases.same(
            "S-CLEAN-014-5",
            "silver.nbp_policy_rates without raw_sha256",
            found=lambda: built()("nbp_policy_rates").replace(
                ", failed: silver.nbp_policy_rates has no raw_sha256", " kept"
            ),
            expected="old table kept",
        )
    for table, column, expected in (
        ("silver.dbw_observations", False, "no: silver.dbw_observations has no raw_sha256"),
        ("silver.dbw_observations", True, "yes"),
        ("gold.fact_population_annual", False, "yes"),
    ):
        words = f"a part of {table}, {'with' if column else 'without'} the column"
        cases.same("S-CLEAN-014-5", words, found=lambda t=table, c=column: part(t, column=c), expected=expected)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
