"""What the checks of OPER-019 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from typing import Any

from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

FILE = "_control/delays.json"


def delay() -> Any:
    """The module under proof."""
    return importlib.import_module("ops.runs.delay")


def release(kpi: str, released: str, file: str = "", published: str = "") -> dict[str, str]:
    """One release as FILE keeps it."""
    return {"kpi": kpi, "released": released, "file": file, "published": published}


def december() -> list[str]:
    """200 KPIs of which 188 are within 8 days: 7 wait for the file, 5 for the publishing."""
    releases = [release(f"good_{n:03}", "2026-12-01", "2026-12-02", "2026-12-09") for n in range(188)]
    releases += [release(f"file_{n}", "2026-12-01", "2026-12-10", "2026-12-11") for n in range(7)]
    releases += [release(f"build_{n}", "2026-12-01", "2026-12-02", "2026-12-12") for n in range(5)]
    return list(delay().text(delay().month(releases, 0, "2026-12-31")))


def named() -> str:
    """The result of December in the words of the issue."""
    lines = december()
    return f'"{lines[0]}", {len([line for line in lines if " days, " in line])} names'


def late(*releases: dict[str, str], today: str = "2026-12-31") -> Any:
    """Percent and late ones."""
    found = delay().month(list(releases), 0, today)
    return found["percent"], [(entry["kpi"], entry["days"], entry["step"]) for entry in found["late"]]


def step(today: str = "2026-12-27") -> tuple[Any, list[str]]:
    """The kept releases after a run, and what it printed. The records hold a failed publishing and two good ones."""

    def entry(kpi: str, planned: str, real: str, state: str) -> dict[str, str]:
        return {"kpi": kpi, "planned": planned, "real": real, "state": state}

    calendar = [
        entry("a", "2026-12-21", "2026-12-22", "arrived"),
        entry("b", "2026-12-15", "", "waiting 12 days"),
        entry("c", "", "", "no date announced"),
        entry("d", "2027-01-15", "", "planned"),
        entry("e", "2026-11-28", "2026-12-24", "arrived"),
    ]
    runs = [("gold.publish", "2026-12-23", "failed"), ("bronze.load", "2026-12-24", "good")]
    runs += [("gold.publish", day, "good") for day in ("2026-12-20", "2026-12-25", "2026-12-26")]
    records = [{"step": name, "end": f"{day}T10:00:00Z", "result": result} for name, day, result in runs]
    before = [
        release("e", "2026-11-28"),
        release("f", "2025-10-01", "2025-10-02", "2025-10-03"),
        release("g", "2026-12-01", "2026-12-02", "2026-12-04"),
    ]
    printed = io.StringIO()
    with (
        Memory({FILE: before}) as memory,
        stand_in("ops.runs.releases", read=lambda: calendar),
        stand_in("ops.runs.record", records=lambda since: records),
        redirect_stdout(printed),
    ):
        delay().main(today)
        kept = sorted(
            " ".join(row[name] for name in ("kpi", "released", "file", "published")) for row in memory.json(FILE)
        )
    return kept, printed.getvalue().splitlines()
