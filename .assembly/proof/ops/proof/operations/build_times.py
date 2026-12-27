"""Scenario check of OPER-012: builds keep their time.

Written by the architect before the code. What is settled:

warehouse/build_parts/times.py
    STATE = "_control/state/build_times.json"
    def keep(tables: dict[str, float], seconds: float, full: bool) -> dict[str, Any]
        tables: "silver.x" to the seconds dbt needed for it ("execution_time", all tries together); seconds: the whole
        build. Answers {"minutes": 25, "tables": 40, "slowest": "silver.x 4.1 min"}, shows it as the notice
        "warehouse build times" and keeps it in STATE with "each": table to minutes. "each" keeps the last time of the
        tables that this build did not touch, so every table has one to compare with.
        A build of what changed may take 60 minutes, a full one 180. Above that a warning "11 minutes over 60" names
        the 5 slowest tables. For each of the 5 slowest that took at least 1 minute more or less than the time before,
        the notice "build times against the build before" holds "silver.x +4.9 min". A storage that does not answer
        gives a warning and changes nothing else.

warehouse/build.py calls it once at the end of every build that ran dbt, also of one that failed. Full is what
ingestion.common.catalog_budget.full_build says about the step silver_gold.build, its selectors and the number of
models of the plan. Tests of dbt are no tables, their time belongs to the build only; skipped tables do not count.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
import json
from pathlib import Path
import re
import tempfile
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["warehouse/build.py", "warehouse/build_parts/times.py"]
STATE = "_control/state/build_times.json"
FORTY = {"silver.x": 246.0, **{f"silver.t{n:02d}": 10.0 + n for n in range(39)}}
SLOW = {"silver.x": 540.0, "silver.b": 480.0, "gold.c": 420.0, "silver.d": 360.0, "gold.e": 300.0, "silver.f": 60.0}


def lines(printed: str, word: str) -> str:
    """The annotations whose text holds this word, without their form."""
    return " | ".join(line for line in printed.splitlines() if re.match(r"\[\w+\]", line) and word in line)


def keep(store: Memory, tables: dict[str, float], minutes: float, full: bool = False) -> tuple[dict[str, Any], str]:
    """What the function answers and what it printed."""
    printed = io.StringIO()
    with redirect_stdout(printed):
        found = importlib.import_module("warehouse.build_parts.times").keep(tables, minutes * 60, full)
    return found, printed.getvalue()


def forty() -> str:
    """The answer for 40 tables in 25 minutes, when the store holds the same."""
    with Memory() as store:
        found, printed = keep(store, FORTY, 25)
        kept = store.json(STATE)
    same = (
        all(kept[name] == found[name] for name in found) and len(kept["each"]) == 40 and kept["each"]["silver.x"] == 4.1
    )
    quiet = "no warning" if "[warning]" not in printed and "[notice] warehouse build times" in printed else printed
    return f"{json.dumps(found, separators=(',', ':'))}, {'kept' if same else kept}, {quiet}"


def warned(minutes: float, full: bool = False) -> str:
    """The warning after a build of so many minutes."""
    with Memory() as store:
        printed = keep(store, SLOW, minutes, full)[1]
    text = lines(printed, "[warning]")
    if not text:
        return "no warning"
    over = re.search(r"\d+ minutes over \d+", text)
    named = [name for name in SLOW if name in text]
    order = sorted(named, key=text.index) == named
    return f"warning: {over[0] if over else text}, {len(named)} names" + (
        "" if order and "silver.f" not in named else text
    )


def compared(second: dict[str, float], *between: dict[str, float]) -> str:
    """What is shown after a second build; silver.x took 4.1 minutes in the first."""
    with Memory() as store:
        for tables in ({"silver.x": 246.0, "gold.c": 120.0}, *between):
            keep(store, tables, 10)
        printed = keep(store, second, 10)[1]
    return ", ".join(re.findall(r"[\w.]+ [+-]\d+\.\d min", printed)) or "nothing"


def no_storage() -> str:
    """The storage does not answer."""
    with Memory() as store:
        store.fail("*")
        found, printed = keep(store, FORTY, 25)
    return f"{found['minutes']} minutes, {'a warning' if '[warning]' in printed else 'no warning'}"


def build(selectors: str, minutes: int, *tries: list[tuple[str, str, float]]) -> str:
    """A whole build with a stand-in for dbt; each try gives name, end and seconds of what ran."""
    program = importlib.import_module("warehouse.build")
    budget = importlib.import_module("ingestion.common.catalog_budget")
    clock, left = [1_000_000.0], list(tries)

    def dbt(_: list[str]) -> tuple[int, list[dict[str, Any]], str]:
        clock[0] += minutes * 60 / len(tries)
        rows = [
            {
                "unique_id": key,
                "status": status,
                "execution_time": seconds,
                "message": "HTTP 429" if status == "error" else "1 row",
            }
            for key, status, seconds in left.pop(0)
        ]
        return int(any(row["status"] in ("error", "fail") for row in rows)), rows, ""

    nodes = {
        key: {"unique_id": key, "schema": "silver", "alias": key[-1], "name": f"poc_{key[-1]}", "config": {}}
        for key in ("model.p.a", "model.p.b", "seed.p.c")
    }
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder, Memory() as store, redirect_stdout(printed):
        (Path(folder) / "target").mkdir()
        (Path(folder) / "target" / "manifest.json").write_text(
            json.dumps({"nodes": nodes, "sources": {}, "metrics": {}})
        )
        with (
            stand_in("ops.steps", steps=lambda root=None: {}),
            mock.patch.object(program, "PROJECT", Path(folder)),
            mock.patch.object(program, "_dbt", side_effect=dbt),
            mock.patch.object(program, "_PROCESS_START", clock[0]),
            mock.patch.object(program, "row_ceilings", return_value={"above_twice": []}),
            mock.patch.object(budget, "full_build_slot", return_value=True),
            mock.patch.object(budget, "_activity", ["silver_gold.build"]),
            mock.patch("time.time", lambda: clock[0]),
            mock.patch("time.monotonic", lambda: clock[0]),
        ):
            code = program.main(selectors)
        kept = store.json(STATE)
    over = re.search(r"\d+ minutes over \d+", printed.getvalue())
    return f"ended {code}, {kept['minutes']} min, {kept['each']}, {over[0] if over else 'in time'}"


def main() -> int:
    """All scenarios of OPER-012."""
    cases = Cases()
    cases.same(
        "S-OPER-012-1",
        "40 tables, 25 min",
        found=forty,
        expected='{"minutes":25,"tables":40,"slowest":"silver.x 4.1 min"}, kept, no warning',
    )
    ran = [("model.p.a", "success", 90.0), ("model.p.b", "skipped", 0.0), ("seed.p.c", "success", 30.0)]
    cases.same(
        "S-OPER-012-1",
        "a whole build; a test is no table and a skipped table has no time",
        found=lambda: build("a", 25, [*ran, ("test.p.t", "pass", 600.0)]),
        expected="ended 0, 25 min, {'silver.a': 1.5, 'silver.c': 0.5}, in time",
    )
    cases.same(
        "S-OPER-012-1",
        "a table that needed two tries, in a build that failed",
        found=lambda: build(
            "a", 20, [("model.p.a", "error", 60.0)], [("model.p.a", "success", 90.0), ("test.p.t", "fail", 1.0)]
        ),
        expected="ended 1, 20 min, {'silver.a': 2.5}, in time",
    )
    cases.same("S-OPER-012-1", "no storage", found=no_storage, expected="25 minutes, a warning")
    cases.same("S-OPER-012-2", "71 min", found=lambda: warned(71), expected="warning: 11 minutes over 60, 5 names")
    cases.same("S-OPER-012-2", "60 min are allowed", found=lambda: warned(60), expected="no warning")
    cases.same("S-OPER-012-2", "a full build of 71 min", found=lambda: warned(71, True), expected="no warning")
    cases.same(
        "S-OPER-012-2",
        "a full build of 200 min",
        found=lambda: warned(200, True),
        expected="warning: 20 minutes over 180, 5 names",
    )
    for selectors, words, end in (
        ("a", "a build of one table", "11 minutes over 60"),
        ("fqn:*", "a full build", "in time"),
    ):
        cases.same(
            "S-OPER-012-2",
            f"{words} that took 71 min",
            found=lambda selectors=selectors: build(selectors, 71, ran),
            expected=f"ended 0, 71 min, {{'silver.a': 1.5, 'silver.c': 0.5}}, {end}",
        )
    cases.same(
        "S-OPER-012-3",
        "silver.x 4.1 then 9.0 min",
        found=lambda: compared({"silver.x": 540.0, "gold.c": 130.0, "gold.new": 600.0}),
        expected="silver.x +4.9 min",
    )
    cases.same(
        "S-OPER-012-3",
        "a build without silver.x between them; it is faster now",
        found=lambda: compared({"silver.x": 60.0}, {"gold.c": 120.0}),
        expected="silver.x -3.1 min",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
