"""What the checks of PUBL-015 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
from functools import cache
import importlib
import io
import json
from typing import Any

from ops.proof.publishing import Publishing, rules, value
from ops.proof.stand_in import stand_in

B = "gold.fact_labour_market_monthly"  # the prices are made from it in the sample
V1, V2 = "06_published/v1/", "06_published/v2/"
OF_B = [f"{V1}kpi/inflation/latest.json", f"{V1}kpi/inflation/series.parquet", f"{V2}kpi/hicp_annual_rate/series.json"]
OF_C = [
    f"{V1}kpi/population/latest.json",
    f"{V1}kpi/population/series.parquet",
    f"{V2}kpi/population_total/series.json",
]
REST = [  # the other published KPIs: one without values in a second run would stop it
    value("gdp_current_prices", "eurostat:NAMA_10_GDP:CP_MEUR:B1GQ", "PL", "2025", 900_000.0),
    value("gdp_per_capita", "eurostat:NAMA_10_PC:CP_EUR_HAB:B1GQ", "PL", "2025", 24_000.0),
    value("gdp_volume_growth", "eurostat:NAMA_10_GDP:CLV_PCH_PRE:B1GQ", "PL", "2025", 3.4),
    value("unemployment_rate", "eurostat:UNE_RT_A:PC_ACT", "PL", "2025", 3.1),
    value("fx_rate", "ecb:EXR:M:PLN:EUR", "PL", "2025", 4.2),
]
WHY = {"reason": "own error", "since": "2026-12-27"}


def values(price: float, people: int) -> list[dict]:
    """One KPI made from B and one from another table."""
    return [
        value("inflation", "eurostat:PRC_HICP_MINR:RCH_A", "PL", "2026-10", price),
        value("population", "gus_bdl:P2137:osoba", "PL", "2025", people),
        *REST,
    ]


FIRST, SECOND = values(2.5, 37_400_000), values(9.9, 37_300_000)


def two_runs(late: list[str], proof: Callable[[Publishing, dict[str, bytes], str], Any], before: bool = True) -> Any:
    """A run with the first values, then one with the second and these late tables; the proof gets the old files and
    what the second run printed."""
    held: dict[str, dict[str, str]] = {}
    late_tables = stand_in("warehouse.build_parts.late_tables", read=lambda: dict(held))
    with rules(), late_tables, Publishing(FIRST) as run:
        if before:
            run.start()
        old = {key: run.body(key) for key in run.keys("06_published/")}
        run.fill(SECOND)
        held.update({table: WHY for table in late})
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            ended = run.start()
        return f"ended with {ended}" if ended else proof(run, old, printed.getvalue())


@cache
def with_b(name: str) -> dict[str, Any]:
    """What the proofs find in one pair of runs in which B is late; "before" with a first run, "never" without."""
    proofs: dict[str, Callable[..., Any]] = (
        {"own": of_c_only, "numbers": numbers, "entry": entry, "lines": lines} if name == "before" else {}
    )
    proofs = proofs or {"numbers": numbers}

    def all_proofs(*given: Any) -> dict[str, Any]:
        return {title: proof(*given) for title, proof in proofs.items()}

    return dict(two_runs([B], all_proofs, before=name == "before"))


def of_c_only(run: Publishing, old: dict[str, bytes], _: str) -> str:
    """Which own files changed."""
    word = {True: "unchanged", False: "new"}
    said = [
        {word[run.body(key) == old[key]] for key in files} if set(files) <= set(run.keys("06_published/")) else {"gone"}
        for files in (OF_C, OF_B)
    ]
    return ", ".join(f"{name} {'/'.join(sorted(found))}" for name, found in zip("CB", said, strict=True))


def numbers(run: Publishing, *_: Any) -> dict[str, Any]:
    """The values in the files with lines of many KPIs."""
    newest = {row["kpi_key"]: row["value"] for row in run.json(f"{V2}latest.json")["values"]}
    names = {row["kpi_key"] for row in run.json(f"{V1}catalog/catalog.json")["kpis"]}
    second = {row["kpi_key"] for row in run.json(f"{V2}catalog.json")["kpis"]}
    return {
        "newest": [newest.get("hicp_annual_rate"), newest.get("population_total")],
        "v1": sorted(names),
        "v2": sorted(second),
    }


def entry(run: Publishing, old: dict[str, bytes], _: str) -> str:
    """The line of the late KPI in the first catalogue."""
    key = f"{V1}catalog/catalog.json"
    before, after = (
        next(row for row in held["kpis"] if row["kpi_key"] == "inflation")
        for held in (json.loads(old[key]), run.json(key))
    )
    return "the same line" if before == after else f"{before} became {after}"


def others(*prefixes: str) -> Callable[..., list[str]]:
    """Which files stayed as they were, byte by byte, among those with these beginnings."""

    def proof(run: Publishing, old: dict[str, bytes], printed: str) -> list[str]:
        wanted = [key for key in sorted(old) if key.startswith(prefixes)]
        asked = [key for key in wanted if f"{key}: unchanged: " in printed]
        return [
            key.removeprefix("06_published/")
            for key in asked
            if key in run.keys("06_published/") and run.body(key) == old[key]
        ]

    return proof


def no_late() -> str:
    """The run with an empty list against a run that knows nothing before: the same files."""

    def files(run: Publishing, _: dict[str, bytes], printed: str) -> dict[str, Any]:
        return {key: still(run, key) for key in run.keys("06_published/")} | {"said": printed.count("unchanged:")}

    empty = two_runs([], files)
    with rules(), stand_in("warehouse.build_parts.late_tables", read=dict), Publishing(SECOND) as run:
        run.start()
        plain = {key: still(run, key) for key in run.keys("06_published/")} | {"said": 0}
    changed = [key for key in empty | plain if empty.get(key) != plain.get(key)]
    with stand_in("warehouse.build_parts.late_tables", read=dict):
        program = importlib.import_module("warehouse.publish_parts.late")
        free = program.late_kpis({"inflation"}) == {} and program.table_of([B]) == ""
    return f"{len(changed)} differences" if free else "a table is called late"


def still(run: Publishing, key: str) -> Any:
    """The content without the times of the run; of briefs.json, which tells what is new, only its name."""
    if key.endswith("briefs.json"):
        return "briefs"
    body = run.body(key)
    if not key.endswith("json"):
        return len(body)
    text = json.dumps(json.loads(body), sort_keys=True)
    marks = {word for word in text.replace('"', " ").split() if word[:3] == "202" and word[10:11] == "T"}
    for mark in marks:
        text = text.replace(mark, "time")
    return text


def lines(_: Publishing, __: dict[str, bytes], printed: str) -> list[str]:
    """What the run said about files, with B for its table."""
    found = [line.replace(B, "B") for line in printed.splitlines() if ": unchanged: " in line and line[0] != "["]
    return sorted(found)


def by_name() -> list[Any]:
    """The names agreed on."""
    late = {B: WHY, "gold.topic_rank": WHY}
    with stand_in("warehouse.build_parts.late_tables", read=lambda: late), Publishing(FIRST):
        program = importlib.import_module("warehouse.publish_parts.late")
        return [
            program.late_kpis({"inflation", "population"}),
            program.late_kpis({"population"}),
            program.table_of(["gold.topic", "gold.topic_rank"]),
            program.table_of(["gold.topic"]),
            program.said("B"),
        ]
