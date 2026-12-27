"""Scenario check of PUBL-015: publishing leaves the files of late tables as they are.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/late.py: copy that
file as it stands and fill in its functions. What is settled here:

- The list of late tables is late_tables.read(). The tables of facts of a KPI follow from gold.bridge_kpi_measure (its
  measures) and gold.dim_indicator (their subject area and frequencies) with measure_keys, subject_areas and fact_names
  of warehouse/kpi.py.
- The own files of a KPI with a late table are not written: v1 kpi/<KPI>/series.parquet and latest.json, v2
  kpi/<KPI>/series.json. The same holds for catalog/<name>.parquet when its table is late, for geo/ when
  silver.prg_units is late, for topics.json when one of TOPIC_TABLES or silver.releases is late, and for v2
  calendar.json when silver.releases is late.
- Files with lines of many KPIs are written: catalog.json, latest.json and briefs.json. The lines of a late KPI are made
  from its published files: in v1 its entry of the published catalog.json is taken over, in v2 its published series.json
  takes the place of a new one, and the comparison with Gold leaves it out. A late KPI without published files is left
  out, like one that was never built.
- For each file that was left as it was the run prints one line "<name of the file>: " + said(table).
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
from functools import cache
import importlib
import io
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.publishing import Publishing, rules, value
from ops.proof.stand_in import stand_in

PROVES = [
    "warehouse/publish_parts/late.py",
    "warehouse/publish_parts/files_v1.py",
    "warehouse/publish_parts/files_v2.py",
]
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


def main() -> int:
    """All cases."""
    cases = Cases()
    one, two, three = (f"S-PUBL-015-{number}" for number in (1, 2, 3))
    cases.same(one, "the own files", found=lambda: with_b("before")["own"], expected="C new, B unchanged")
    good = sorted({row["kpi"] for row in REST} | {"population"})
    second = ["gdp_nominal", "gini", "hicp_annual_rate", "population_total"]
    cases.same(
        one,
        "newest values and catalogues",
        found=lambda: with_b("before")["numbers"],
        expected={
            "newest": [2.5, 37_300_000],
            "v1": sorted([*good, "inflation"]),
            "v2": second,
        },
    )
    cases.same(one, "catalogue line", found=lambda: with_b("before")["entry"], expected="the same line")
    cases.same(
        one,
        "never published",
        found=lambda: with_b("never")["numbers"],
        expected={"newest": [None, 37_300_000], "v1": good, "v2": [key for key in second if key != "hicp_annual_rate"]},
    )
    cases.same(
        one,
        "other late tables",
        found=lambda: two_runs(
            ["gold.kpi_measure", "gold.topic_matches", "silver.prg_units", "silver.releases"], others(V1, V2)
        ),
        expected=[
            "v1/catalog/kpi_measure.parquet",
            "v1/geo/country.geojson",
            "v1/geo/gmina.geojson",
            "v1/geo/powiat.geojson",
            "v1/geo/voivodeship.geojson",
            "v1/review/topics.json",
            "v2/calendar.json",
        ],
    )
    cases.same(two, "nothing is late", found=no_late, expected="0 differences")
    cases.same(
        three,
        "report",
        found=lambda: with_b("before")["lines"],
        expected=[f"{name}: " + "unchanged: B is late" for name in OF_B],
    )
    cases.same(
        three,
        "names",
        found=by_name,
        expected=[{"inflation": B}, {}, "gold.topic_rank", "", "unchanged: B is late"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
