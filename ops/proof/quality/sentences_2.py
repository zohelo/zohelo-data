"""Scenario check of QUAL-012: a failed check speaks plainly.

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
from ops.proof.worlds.quality_sentences import module

PROVES = ["warehouse/quality/sentences.py", "warehouse/quality/sentences.yaml", "warehouse/quality/steps.yaml"]


def main() -> int:
    """All scenarios of QUAL-012."""
    cases = Cases()
    prices = "gold.fact_prices_monthly"
    cases.same(
        "S-QUAL-012-1",
        "fact_grain, 3 rows",
        found=lambda: '"' + module().sentence("fact_grain", 3, prices, "2026-12-20") + '"',
        expected='"fact_prices_monthly has 3 values twice. Prices stay as of 20 Dec. The maintainer has to act."',
    )
    cases.same(
        "S-QUAL-012-1",
        "1 row of a table that is no fact, and no day",
        found=lambda: module().sentence("fact_grain", 1, "silver.nbp_rates", ""),
        expected="nbp_rates has 1 value twice. The last content stays. The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-012-1",
        "a table that is no fact, first days of a month",
        found=lambda: module().sentence("bis_series_not_empty", 1, "silver.bis_observations", "2026-12-03"),
        expected="bis_observations has 1 series without values. The table stays as of 3 Dec. "
        "The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-012-1",
        "the labour market",
        found=lambda: module().sentence("fact_keys", 2, "gold.fact_labour_market_monthly", "2026-12-20"),
        expected="fact_labour_market_monthly has 2 rows with an empty key or a key outside its list. "
        "Labour market stays as of 20 Dec. The maintainer has to act.",
    )
    cases.same(
        "S-QUAL-012-2",
        "a check without words is still named",
        found=lambda: module().sentence("new_check", 2, "silver.a", ""),
        expected="a did not pass the check new_check. The last content stays. The maintainer has to act.",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
