"""Scenario check of OPER-027: everything comes back from the original files, within 7 days.

Written by the architect before the code. The part "If all tables are lost" of docs/operating.md is written already.
What the coder has to know:

    ops/runs/all_back.py, started by hand: python -m ops.runs.all_back [<source> ...]
    STATE = "_control/state/all_back.json", GOAL = 7
    restore(source: str) -> None    one source: python -m ops.restore_from_archive --source <source> --apply, then
                run.py activity --source <source> --activity bronze.load, then the build (warehouse.build.main) of the
                tables under "silver" in ingestion/sources/<source>.yaml, when dbt builds them. Each is a program of
                its own (subprocess, sys.executable, the folder of the repository); one that fails breaks off with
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
from ops.proof.worlds.operations_all_back import TRIALS, module, sizes

PROVES = ["ops/runs/all_back.py", "ops/runs/steps.yaml", "docs/operating.md"]


def main() -> int:
    """All scenarios of OPER-027."""
    cases = Cases()
    old = {"source": "a", "date": "2025-01-01", "minutes": 900}
    second = "S-OPER-027-2"
    third = "S-OPER-027-3"
    cases.same(
        second,
        "4 trials",
        found=lambda: f'"{module().text(module().estimate(TRIALS, sizes(162_000)))}"',
        expected='"about 5 days, goal 7"',
    )
    cases.same(
        second,
        "only the last four trials count, and those of a known source",
        found=lambda: module().estimate([old, *TRIALS, old | {"source": "gone"}], sizes(162_000))["days"],
        expected=5,
    )
    cases.same(
        second,
        "no trial",
        found=lambda: module().text(module().estimate([], sizes(1000))),
        expected="no trial yet, goal 7",
    )
    cases.same(
        third,
        "1 alert, 3 names",
        found=lambda: module().estimate(TRIALS, sizes(300_000)),
        expected={"days": 9, "longest": ["eurostat", "gus_bdl", "gus_dbw"]},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
