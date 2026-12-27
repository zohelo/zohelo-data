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

from contextlib import redirect_stdout
import importlib
import io
from pathlib import Path
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line
from ops.proof.store import Store, sample

PROVES = ["ops/runs/all_back.py", "ops/runs/steps.yaml", "docs/operating.md"]
ROOT = Path(__file__).resolve().parents[3]
STATE = "_control/state/all_back.json"
SOURCE, TABLE = "nbp_interest_rates", "silver.nbp_policy_rates"
MB = 1_000_000
TRIALS = [{"source": name, "date": f"2026-0{n}-01", "minutes": 4} for n, name in enumerate("abcd", 1)]


def module() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.runs.all_back")


def sizes(total: int) -> dict[str, int]:
    """Four sources of 100 MB that were tried, and three that make up the rest of `total` MB."""
    rest = total - 400
    big = {"eurostat": rest * 6 // 10 * MB, "gus_bdl": rest * 3 // 10 * MB, "gus_dbw": rest // 10 * MB}
    return dict.fromkeys("abcd", 100 * MB) | big


def back() -> str:
    """The tables of one source made the way of every day, against those that come back in an empty store."""

    def land(store: Store) -> None:
        for entity in ("rates_archive", "rates_current"):
            store.land(
                SOURCE, entity, sample(SOURCE, f"{entity}.xml"), version="20231005T000000Z", ingested="20231006T000000Z"
            )

    def rows(store: Store) -> list[dict[str, Any]]:
        return [{key: value for key, value in row.items() if not key.endswith("_at")} for row in store.rows(TABLE)]

    with Store() as store:
        land(store)
        store.step(SOURCE, "bronze.load")
        store.build("nbp_policy_rates")
        before = rows(store)
    with Store() as store:
        land(store)
        module().restore(SOURCE)
        after = rows(store)
    return f"{len([row for row in before if row not in after]) + abs(len(before) - len(after))} differences"


def run(count: int, done: int, fails: int = 0, given: tuple[str, ...] = ()) -> dict[str, Any]:
    """A restore of `count` sources of which `done` are back; the source number `fails` breaks off."""
    names = [f"source_{number:03}" for number in range(count)]
    calls: list[str] = []

    def restore(source: str) -> None:
        if fails and source == names[fails]:
            raise RuntimeError(f"{source}: bronze.load ended with 1")
        calls.append(source)

    listed = {name: {"bronze": ["bronze.a"]} for name in names} | {"not_loaded": {}}
    printed = io.StringIO()
    end: Any = ""
    with (
        Memory({STATE: {"done": names[:done]}} if done else {}) as memory,
        mock.patch("ingestion.common.r2.sources", lambda: listed),
        mock.patch.multiple(module(), restore=restore, shared=lambda: calls.append("shared")),
        redirect_stdout(printed),
    ):
        try:
            end = module().main(list(given))
        except RuntimeError as error:
            end = str(error)
        state = memory.json(STATE)
    left = [line for line in printed.getvalue().splitlines() if line.endswith(" left")]
    kept = len(state["done"]) if isinstance(state, dict) else state
    return {"left": left[:1], "calls": calls, "end": end, "state": kept}


def step(total: int, today: str = "2027-01-01") -> tuple[str, list[str], list[str]]:
    """The step with originals of `total` MB: what it printed, the alerts and the closed ones."""
    alerts: list[str] = []
    closed: list[str] = []

    def raise_alert(cause: str, what: str, since: str, affected: str, *_: Any, **__: Any) -> None:
        named = [name for name in sizes(total) if re.search(rf"\b{name}\b", affected) and len(name) > 1]
        alerts.append(f"{cause}: {len(named)} names")

    held = sizes(total)
    listed = {name: {"bronze": ["bronze.a"]} for name in held}

    def pages(*_: Any, **given: Any) -> list[dict[str, Any]]:
        folder, _, source = given["Prefix"].rstrip("/").partition("/")
        share = {"01_landing": 1, "05_archive": 3}[folder]
        return [{"Contents": [{"Key": f"{given['Prefix']}x", "Size": held[source.split("/")[0]] * share // 4}]}]

    client = mock.Mock()
    client.get_paginator.return_value.paginate = pages
    printed = io.StringIO()
    with (
        Memory(),
        stand_in("ops.runs.rebuild_trial", trials=lambda: TRIALS),
        stand_in("ops.alerts.cause", raise_alert=raise_alert, close_alert=lambda cause, run="": closed.append(cause)),
        mock.patch("ingestion.common.r2.sources", lambda: listed),
        mock.patch("ingestion.common.r2.s3", lambda: client),
        mock.patch("ingestion.common.r2.storage_client", lambda *_, **__: client),
        redirect_stdout(printed),
    ):
        module().quarter(today)
    return printed.getvalue().strip(), alerts, closed


def described() -> str:
    """The commands that docs/operating.md gives for this case, by the names of their programs."""
    text = (ROOT / "docs/operating.md").read_text(encoding="utf-8")
    part = text.partition("## If all tables are lost")[2].partition("\n## ")[0]
    named = [name for name in re.findall(r"python -m (ops\.[\w.]+)", part) if importlib.util.find_spec(name)]
    return ", ".join(dict.fromkeys(named))


def main() -> int:
    """All scenarios of OPER-027."""
    cases = Cases()
    old = {"source": "a", "date": "2025-01-01", "minutes": 900}
    first, second, third, fourth = (f"S-OPER-027-{number}" for number in range(1, 5))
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
    cases.same(first, "the step list", found=described, expected="ops.runs.all_back")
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
        second,
        "the step; the archive counts too",
        found=lambda: step(162_000),
        expected=("about 5 days, goal 7", [], ["all_back:days"]),
    )
    cases.same(
        second,
        "monthly, at work in the first month of a quarter",
        found=lambda: (step_line("ops/runs/steps.yaml", "runs.all_back"), step(162_000, "2027-02-01")),
        expected=("ops.runs.all_back:quarter, when: monthly", ("", [], [])),
    )
    cases.same(
        third,
        "9 days",
        found=lambda: step(300_000),
        expected=("about 9 days, goal 7", ["all_back:days: 3 names"], []),
    )
    cases.same(
        third,
        "1 alert, 3 names",
        found=lambda: module().estimate(TRIALS, sizes(300_000)),
        expected={"days": 9, "longest": ["eurostat", "gus_bdl", "gus_dbw"]},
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
