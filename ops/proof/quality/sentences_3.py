"""Scenario check of QUAL-013: a failed check speaks plainly.

Written by the architect before the code. The words stand in
warehouse/quality/sentences.yaml, which is given: "groups" (a pattern of names to its words, in order) and "sentences"
(the name of a check to its words). warehouse/quality/sentences.py reads that file and has

    problem(check: str, root: Path = ROOT) -> str
        The words for a check, with <table> and <n> still in them: from "sentences", else from the line
        "-- sentence: <words>" in warehouse/tests/<check>.sql, else of the first of "groups"
        that fits the name, else "".
    sentence(check: str, rows: int, table: str, last_good: str) -> str
        problem() filled in, then "Prices stay as of 20 Dec." and "The maintainer has to act.", one space between. table
        comes as "gold.fact_prices_monthly" and is said without "gold.". The second sentence names the subject of a
        table fact_<subject>_<frequency>, by the column name_en of warehouse/seeds/subject_area.csv ("Labour market
        stays", a name with an s at its end "stay"); of any other table it says "The table stays as of 20 Dec."
        last_good is "2026-12-20"; "" gives "The last content stays." With 1 row
        the word after the number loses its s: "1 value twice" ("series" keeps it).
        A check without words says "<table> did not pass the check <check>."
    check_pull_request(root: Path) -> list[str]
        The names of the files in warehouse/tests (without .sql, not those of the folder generic) for which problem()
        is empty, in the order of the alphabet. ops/runs/find_rules.py starts it.
    failed(table: str, error: str) -> None
        The function for the place table_failed (.assembly/agreed/warehouse/build_parts/places.py). dbt writes about a
        failed check
            Failure in test fact_grain (tests/fact_grain.sql)
              Got 3 results, configured to fail if != 0
        It prints "::error::" and the sentence of every failed check in the text, one per line. When there is none, it
        prints "::error::fact_prices_monthly could not be built." and the two last sentences. last_good is the one of
        the table in _control/state/build.json, a list of {"table", "last_good", ...}; "" when the file or the table is
        missing. Read it with r2.storage_client() (from ingestion.common import r2).

warehouse/quality/steps.yaml: quality.sentences: {run: "warehouse.quality.sentences:failed", at: table_failed}
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.worlds.quality_sentences import FAILED, said

PROVES = ["warehouse/quality/sentences.py", "warehouse/quality/sentences.yaml", "warehouse/quality/steps.yaml"]


def main() -> int:
    """All scenarios of QUAL-013."""
    cases = Cases()
    prices = "gold.fact_prices_monthly"
    kept = {"_control/state/build.json": [{"table": "gold.x"}, {"table": prices, "last_good": "2026-12-20"}]}
    cases.same(
        "S-QUAL-013-1",
        "the build tells it about a failed table",
        found=lambda: said(prices, FAILED, kept),
        expected=[
            f"::error::fact_prices_monthly has {what} Prices stay as of 20 Dec. The maintainer has to act."
            for what in ("3 values twice.", "1 row with an empty key.")
        ],
    )
    cases.same(
        "S-QUAL-013-1",
        "a failure that is no check, without a kept state",
        found=lambda: said(prices, "Runtime Error in model fact_prices_monthly\n  out of memory", {}),
        expected=[
            "::error::fact_prices_monthly could not be built. The last content stays. The maintainer has to act."
        ],
    )
    cases.same(
        "S-QUAL-013-1",
        "it is told by the build",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.sentences"),
        expected="warehouse.quality.sentences:failed, at: table_failed",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
