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

import importlib
from typing import Any

from ops.proof.cases import Cases
from ops.proof.step_line import step_line

PROVES = ["ops/runs/releases.py", "ops/runs/steps.yaml"]


def one(planned: str = "", file: str = "", today: str = "2026-12-27") -> dict[str, Any]:
    """The entry of one KPI."""
    module = importlib.import_module("ops.runs.releases")
    announced, arrived = {"a": planned} if planned else {}, {"a": file} if file else {}
    entries = module.calendar([{"kpi": "a", "source": "gios"}], announced, arrived, today)
    return dict(entries[0])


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
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
