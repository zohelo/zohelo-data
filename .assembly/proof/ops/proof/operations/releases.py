"""Scenario check of OPER-018: the planned and the real date of the next release of every published KPI.

Written by the architect before the code. The names of ops/runs/releases.py are agreed in
.assembly/agreed/ops/runs/releases.py. What the coder also has to know:

    calendar()  In the order of kpis. "arrived" when the file is of the planned day or later, then real is the day of
                the file; an older file is no arrival and real stays "". "planned" up to and on the planned day,
                "waiting <n> days" from the day after it ("waiting 1 day" on the first). Without a planned day all
                dates are "" and state is "no date announced".
    main(today: str = "")  today is the present day in UTC when it is not given.
        kpis       the names that warehouse.kpi_rules.status.published() gives, sorted; source is the source_system
                   with the lowest priority number in warehouse/seed_rows/kpi_measure/*.csv.
        announced  two questions to ingestion.common.r2.sql: release_id, publisher and release_date of silver.releases,
                   and release_id and kpi_key of gold.bridge_release_kpi; they are joined here. A key of the bridge
                   that is a v2_key in warehouse/seed_rows/kpi_v2_map/*.csv with a concept_key means that KPI.
                   The planned day is the newest announced day up to today while its file is missing or at most 14
                   days old; else the next announced day, or the last one when no next one is known.
        arrived    the day of the newest receipt of the publisher's own sources of the KPI, that is source_system
                   <publisher> or <publisher>_...: the names under 01_landing/<source_system>/snapshot/ in the bucket
                   STORAGE_LANDING_BUCKET_NAME end with "__<ingested>.receipt.json", <ingested> as 20261230T081500Z.
                   When the entity (the folder of the file) equals the second part of a measure_key_pattern, large and
                   small letters alike, only those files count. Only names are listed, no receipt is opened, and every
                   source is listed once.
        It keeps the list as FILE in the bucket STORAGE_LAKEHOUSE_BUCKET_NAME (ingestion.common.r2.storage_client())
        and prints "<kpi>: waiting <n> days" for every KPI that waits. read() gives [] when there is no FILE.
    steps.yaml  runs.releases: {run: "ops.runs.releases:main", when: daily}
"""

from __future__ import annotations

from contextlib import redirect_stdout
import importlib
import io
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["ops/runs/releases.py", "ops/runs/steps.yaml"]
FILE = "_control/releases.json"
RELEASES = [
    {"release_id": "r1", "publisher": "eurostat", "release_date": "2026-12-27"},
    {"release_id": "r2", "publisher": "eurostat", "release_date": "2027-01-28"},
    {"release_id": "r3", "publisher": "eurostat", "release_date": "2026-12-29"},
    {"release_id": "r4", "publisher": "eurostat", "release_date": "2026-11-20"},
    {"release_id": "r5", "publisher": "eurostat", "release_date": "2027-01-07"},
]
BRIDGE = [
    {"release_id": "r1", "kpi_key": "unemployment_rate"},
    {"release_id": "r2", "kpi_key": "unemployment_rate"},
    {"release_id": "r3", "kpi_key": "inflation"},
    {"release_id": "r4", "kpi_key": "gdp_per_capita"},
    {"release_id": "r5", "kpi_key": "gdp_per_capita"},
]


def one(planned: str = "", file: str = "", today: str = "2026-12-27") -> dict[str, Any]:
    """The entry of one KPI."""
    module = importlib.import_module("ops.runs.releases")
    announced, arrived = {"a": planned} if planned else {}, {"a": file} if file else {}
    entries = module.calendar([{"kpi": "a", "source": "gios"}], announced, arrived, today)
    return dict(entries[0])


def receipt(source: str, entity: str, day: str) -> str:
    """The name of a receipt in Landing."""
    return f"01_landing/{source}/snapshot/data/{entity}/1__{day.replace('-', '')}T081500Z.receipt.json"


def answer(query: str) -> list[dict[str, Any]]:
    """The two tables; dates come as text."""
    return [dict(row) for row in (BRIDGE if "bridge_release_kpi" in query else RELEASES)]


def step() -> tuple[list[str], list[str]]:
    """The kept calendar of four KPIs on 30 December, and the printed lines about waiting."""
    files = [
        receipt("eurostat", "une_rt_q", "2026-09-01"),
        receipt("eurostat", "PRC_HICP_MINR", "2026-12-29"),
        receipt("eurostat", "NAMA_10_PC", "2026-11-21"),
        receipt("eurostat", "SOMETHING_ELSE", "2026-12-30"),
        receipt("world_bank_wdi", "all", "2026-12-30"),
    ]
    names = {"unemployment_rate", "inflation", "gdp_per_capita", "fx_rate"}
    printed = io.StringIO()
    with (
        Memory(dict.fromkeys(files, b"{}")) as memory,
        stand_in("warehouse.kpi_rules.status", published=lambda: names),
        mock.patch("ingestion.common.r2.sql", answer),
        redirect_stdout(printed),
    ):
        module = importlib.import_module("ops.runs.releases")
        module.main("2026-12-30")
        kept = memory.json(FILE)
        if module.read() != kept:
            return ["read() gives something else"], []
    waiting = [line for line in printed.getvalue().splitlines() if "waiting" in line]
    return [f"{e['kpi']}: {e['planned']}, {e['real']}, {e['state']}" for e in kept], waiting


def main() -> int:
    """All scenarios of OPER-018."""
    cases = Cases()

    def dates(planned: str, file: str = "", today: str = "2026-12-27") -> str:
        entry = one(planned, file, today)
        return f"planned {entry['planned']}, real {entry['real'] or 'empty'}"

    cases.same(
        "S-OPER-018-1",
        "announced for 30 December",
        found=lambda: dates("2026-12-30"),
        expected="planned 2026-12-30, real empty",
    )
    cases.same(
        "S-OPER-018-1",
        "the whole entry, on the day itself and with an older file",
        found=lambda: one("2026-12-30", "2026-12-29", "2026-12-30"),
        expected={"kpi": "a", "planned": "2026-12-30", "real": "", "state": "planned"},
    )
    cases.same(
        "S-OPER-018-1",
        "it runs every day",
        found=lambda: step_line("ops/runs/steps.yaml", "runs.releases"),
        expected="ops.runs.releases:main, when: daily",
    )
    cases.same(
        "S-OPER-018-2",
        "file of 2026-12-30",
        found=lambda: f"real {one('2026-12-30', '2026-12-30', '2026-12-31')['real']}",
        expected="real 2026-12-30",
    )
    cases.same(
        "S-OPER-018-2",
        "a file two days after the planned day",
        found=lambda: one("2026-12-30", "2027-01-01", "2027-01-02"),
        expected={"kpi": "a", "planned": "2026-12-30", "real": "2027-01-01", "state": "arrived"},
    )
    cases.same(
        "S-OPER-018-3",
        "GIOS",
        found=lambda: f'"{one(file="2026-12-26")["state"]}"',
        expected='"no date announced"',
    )
    cases.same(
        "S-OPER-018-3",
        "it has no dates",
        found=lambda: one(file="2026-12-26"),
        expected={"kpi": "a", "planned": "", "real": "", "state": "no date announced"},
    )
    cases.same(
        "S-OPER-018-4",
        "planned 27 Dec, today 30 Dec",
        found=lambda: one("2026-12-27", "2026-12-01", "2026-12-30")["state"],
        expected="waiting 3 days",
    )
    cases.same(
        "S-OPER-018-4",
        "the first day",
        found=lambda: one("2026-12-29", "", "2026-12-30")["state"],
        expected="waiting 1 day",
    )
    cases.same(
        "S-OPER-018-4",
        "the step: one waits, one arrived, one has its next release, one has none",
        found=step,
        expected=(
            [
                "fx_rate: , , no date announced",
                "gdp_per_capita: 2027-01-07, , planned",
                "inflation: 2026-12-29, 2026-12-29, arrived",
                "unemployment_rate: 2026-12-27, , waiting 3 days",
            ],
            ["unemployment_rate: waiting 3 days"],
        ),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
