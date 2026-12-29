"""Scenario check of OPER-071: everything comes back from the original files, within 7 days.

Written by the architect before the code. The part "If all tables are lost" of docs/operating.md is written already.
What the coder has to know:

    ops/runs/all_back.py, started by hand: python -m ops.runs.all_back [<source> ...]
    STATE = "_control/state/all_back.json", GOAL = 7
    restore(source: str) -> None    one source: python -m ops.restore_from_archive --source <source> --apply, then
                run.py activity --source <source> --activity bronze.load, then the build (warehouse.build.main) of the
                tables under "silver" in ingestion/sources/<source>.yaml, when dbt builds them; its first argument is
                one text, "silver.a silver.b". Each is a program of its own (subprocess, sys.executable, the folder of
                the repository); one that fails breaks off with
                RuntimeError "<source>: <step> ended with <n>".
    shared() -> None    after the last source, in the same way: run.py activity --source platform with silver_gold.build
                --filter fqn:*, gold.facts, gold.publish and serving.refresh_index; before gold.publish the activity
                gold.observations --filter * of every source that has it.
    main(argv: list[str] | None = None) -> int
                all sources of ingestion.common.r2.sources() with "bronze", by name, or the ones given. STATE, in the
                bucket STORAGE_LAKEHOUSE_BUCKET_NAME, holds {"done": [<source>, ...]} and is written after every source.
                A new start leaves out what is done and first prints "88 left". When a source fails the error ends the
                program and the state stays. At the end comes shared(), and then STATE is deleted. With sources given,
                shared() is left out.
    estimate(trials: list[dict], sizes: dict[str, int]) -> dict
                {"days", "longest"}: the minutes of the last four trials for their bytes give the speed. days is the
                time of all sources one after another, rounded up; longest: the 3 sources that take longest, the longest
                first. A trial of a source without a size is left out before. days is 0 when no trial is left.
    text(found: dict) -> str        "about 5 days, goal 7"; "no trial yet, goal 7" for 0 days.
    quarter(today: str = "") -> int     the step. Only in January, April, July and October; in other months it asks
                nothing. trials come from ops.runs.rebuild_trial.trials(). sizes: the bytes of the original files in the
                bucket STORAGE_LANDING_BUCKET_NAME under 01_landing/<source>/ and 05_archive/<source>/, for the sources
                of main(). It prints text(). Above GOAL one alert, cause "all_back:days", with the 3 names in affected;
                otherwise it closes that alert.
    steps.yaml  runs.all_back: {run: "ops.runs.all_back:quarter", when: monthly}
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_all_back import STATE, back, run

PROVES = ["ops/runs/all_back.py", "ops/runs/steps.yaml", "docs/operating.md"]


def main() -> int:
    """All scenarios of OPER-071."""
    cases = Cases()
    first = "S-OPER-071-1"
    fourth = "S-OPER-071-4"
    cases.same(first, "a source comes back in an empty store", found=back, expected="0 differences")
    cases.same(
        first,
        "3 sources, then the shared tables",
        found=lambda: run(3, 0),
        expected={
            "left": ["3 left"],
            "calls": ["source_000", "source_001", "source_002", "shared"],
            "end": 0,
            "state": f"no file {STATE}",
        },
    )
    cases.same(
        first,
        "only the one that is given",
        found=lambda: run(3, 0, 0, ("source_001",))["calls"],
        expected=["source_001"],
    )
    cases.same(fourth, "60 of 148 done", found=lambda: run(148, 60)["left"][0], expected="88 left")
    cases.same(
        fourth,
        "it goes on after the last one that is back",
        found=lambda: (run(148, 60)["calls"][0], len(run(148, 60)["calls"])),
        expected=("source_060", 89),
    )
    cases.same(
        fourth,
        "it stops half way and keeps what is done",
        found=lambda: run(5, 0, 2),
        expected={
            "left": ["5 left"],
            "calls": ["source_000", "source_001"],
            "end": "source_002: bronze.load ended with 1",
            "state": 2,
        },
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
