"""Scenario check of OPER-068: a table is made again from its original files and compared with the live one.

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

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.worlds.operations_rebuild_trial import DAYS, SOURCE, step

PROVES = ["ops/runs/rebuild_trial.py", "ops/runs/steps.yaml"]


def main() -> int:
    """All scenarios of OPER-068."""
    cases = Cases()
    good = {"date": "2026-12-01", "equal": True, "rows": 390, "minutes": 4, "missing": []}
    keys = [f"ref|{day}" for day in DAYS[7:10]]
    bad = good | {"equal": False, "missing": keys}
    old = {"source": "x", "date": "2026-09-30", "equal": True, "rows": 1, "minutes": 1, "missing": []}

    first = "S-OPER-068-1"
    second = "S-OPER-068-2"
    third = "S-OPER-068-3"
    cases.same(
        first,
        "nbp_interest_rates, 390 rows",
        found=lambda: step(good, [old]),
        expected=(
            f"{SOURCE}: equal, 4 minutes, 390 rows",
            [],
            [f"rebuild:{SOURCE}"],
            [("x", "2026-09-30"), (SOURCE, "2026-12-01")],
        ),
    )

    def alert() -> str:
        printed, alerts, closed, _ = step(bad, [])
        shown = [cause for cause, affected in alerts if all(key in affected for key in keys)]
        right = printed.startswith(f"{SOURCE}: not equal, ") and shown == [f"rebuild:{SOURCE}"] and not closed
        return f"{len(alerts)} alert, live table {'unchanged' if right else f'? {printed} {alerts} {closed}'}"

    cases.same(second, "one alert with the 3 keys", found=alert, expected="1 alert, live table unchanged")
    cases.same(
        third,
        "a source of this quarter is enough",
        found=lambda: step(good, [old | {"date": "2026-10-01"}])[3],
        expected=[("x", "2026-10-01")],
    )
    cases.same(
        third,
        "it is asked every month",
        found=lambda: step_line("ops/runs/steps.yaml", "runs.rebuild_trial"),
        expected="ops.runs.rebuild_trial:main, when: monthly",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
