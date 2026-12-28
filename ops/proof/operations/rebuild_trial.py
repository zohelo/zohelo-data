"""Scenario check of OPER-020: a table is made again from its original files and compared with the live one.

Written by the architect before the code. The names of ops/runs/rebuild_trial.py are agreed in
.assembly/agreed/ops/runs/rebuild_trial.py. What the coder also has to know:

    The copy is made in the temporary store of the proofs (ops/proof/store.py), a store on the machine of the run. So
    the live tables cannot be touched, and the copy is gone when the store is closed. The store takes every key of
    production away while it is open; therefore originals() and live() are read before it.
    originals(source) -> dict[str, bytes]     every key under 01_landing/<source>/snapshot/ with its bytes. A receipt
                whose file has moved to the Archive gives the bytes of the Archive copy under the key of the file
                (ingestion.common.r2: archive_key, raw_chunks; ops/restore_from_archive.py shows how). A file whose
                bytes are not found is left out.
    live(table) -> list[dict]                 all rows, with ingestion.common.r2.catalog().
    trial()     the tables are the entries "silver" of ingestion/sources/<source>.yaml. In the store: put the files into
                the bucket "landing", step(source, "bronze.load"), build(<models>), rows(<table>). The key of a row is
                the column_name of the test "unique" of the model in warehouse/models/silver/<source>/_*.yml: the
                columns, joined by "|", or the whole row when there is no such test. missing: the keys as text, sorted.
                equal: the same rows, without the columns whose name ends with "_at". rows: the rows of the live
                tables. minutes: whole minutes, at least 1.
    main(today: str = "")  a trial only when none of the kept trials is of the present quarter. The candidates are the
                sources of ingestion.common.r2.sources() with "bronze" and "silver" in the YAML, sorted by name. FILE is
                kept in the bucket STORAGE_LAKEHOUSE_BUCKET_NAME, the new trial last. It prints "nbp_interest_rates:
                equal, 4 minutes, 390 rows", or "nbp_interest_rates: not equal, ..." and raises one alert with the
                cause "rebuild:<source>"; the first 20 missing keys stand in affected. After an equal one it closes
                that alert. moto, which the store needs, comes from ops/proof/requirements.txt: install it from there
                when it is missing.
    next_source()  a source without a trial first, by the order of the list.
    steps.yaml  runs.rebuild_trial: {run: "ops.runs.rebuild_trial:main", when: monthly}
"""

from __future__ import annotations

from typing import Any

from ops.proof.cases import Cases
from ops.proof.worlds.operations_rebuild_trial import DAYS, moved, rows, trial

PROVES = ["ops/runs/rebuild_trial.py", "ops/runs/steps.yaml"]


def main() -> int:
    """All scenarios of OPER-020."""
    cases = Cases()
    good = {"date": "2026-12-01", "equal": True, "rows": 390, "minutes": 4, "missing": []}
    keys = [f"ref|{day}" for day in DAYS[7:10]]
    good | {"equal": False, "missing": keys}
    live: list[dict[str, Any]] = []

    def equal() -> str:
        live.extend(rows(DAYS))
        found = trial(DAYS, live)
        timed = found["minutes"] in range(1, 9)
        return f"equal {found['equal']}, {found['rows']} rows, {found['missing']}, minutes {timed}"

    def less() -> str:
        found = trial([day for day in DAYS if f"ref|{day}" not in keys], live)
        return f"equal {found['equal']}, {found['rows']} rows, {found['missing']}"

    def other() -> str:
        found = trial(DAYS, [*live[:-1], live[-1] | {"rate_pct": 1}] if live else [])
        return f"equal {found['equal']}, {found['missing']}"

    first = "S-OPER-020-1"
    second = "S-OPER-020-2"
    cases.same(
        first, "the table is made again and compared", found=equal, expected="equal True, 390 rows, [], minutes True"
    )
    cases.same(
        first, "files that moved to the Archive are found", found=moved, expected={"/a/1__2.zip": 2, "/b/1__2.zip": 3}
    )
    cases.same(second, "387 of 390", found=less, expected=f"equal False, 390 rows, {keys}")
    cases.same(second, "a changed value is not equal", found=other, expected="equal False, []")

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
