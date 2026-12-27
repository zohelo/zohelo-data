"""Scenario check of QUAL-002: one failure does not stop the others.

Written by the architect before the code. warehouse/quality/independent.py holds

    FILE = "_control/state/build.json"      a JSON list of the entries of states(), in the lakehouse bucket

    outcome(result: dict[str, str]) -> str
        result: table to "built", "failed" or "skipped", as the place "end" of the build gets it. Answers
        "built: C; kept: A, B", the names in the order of the alphabet; "nothing" stands for no names.
    states(result, late, refused, measures, before, today) -> list[dict[str, str]]
        late: warehouse.build_parts.late_tables.read(): table to {"reason": "own error" or "waits for A", "since"}.
        refused: as refused() answers. measures: the rows of the list kpi_measure (warehouse/seed_rows.py).
        before: the entries kept last time. Each entry is
        {"source", "table", "state", "reason", "last_good"}, in the order of the names of the tables:
          a built table       source "warehouse", "good", "", today
          a table not built   source "warehouse", "late", "its own error" or "waits for A", and last_good of its entry
                              in before ("" when there is none). A failed table that late does not name has its own
                              error, a skipped one "waits for a failed table".
          a table that is not in result   its entry of before stays as it is
          a refused block     its source, table "gus_bdl:P2425", "late", the reason it was refused for, ""
          a KPI that reads it the same source, table "kpi:population_density", "late", "waits for gus_bdl:P2425", "".
                              A KPI reads a block when a measure_key_pattern of its source begins with "gus_bdl:P2425:".
                              Entries of blocks and KPIs are made anew each time, they are never taken from before.
    refused() -> list[dict[str, str]]
        {"source", "block", "reason"} of every row of the table gold.observations_rejected (source_system, block,
        error) through ingestion.common.r2.catalog(). A row whose error begins with "excluded: " is no failure and is
        left out; a table that does not exist gives an empty list.
    ended(result: dict[str, str]) -> None
        The function for the place "end": prints outcome(result), then reads FILE, puts it all together and writes FILE.
        Files are read and written with r2.storage_client() (from ingestion.common import r2).

warehouse/quality/steps.yaml: quality.independent: {run: "warehouse.quality.independent:ended", at: end}
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["warehouse/quality/independent.py", "warehouse/quality/steps.yaml"]
RESULT = {"C": "built", "B": "skipped", "A": "failed"}
LATE = {"A": {"reason": "own error", "since": "2026-12-27"}, "B": {"reason": "waits for A", "since": "2026-12-27"}}
REFUSED = [{"source": "gus_bdl", "block": "P2425", "reason": "unit changed"}]
MEASURES = [
    {"kpi_key": "population_density", "source_system": "gus_bdl", "measure_key_pattern": "gus_bdl:P2425:osoba:%"},
    {"kpi_key": "population", "source_system": "gus_bdl", "measure_key_pattern": "gus_bdl:P24251:osoba:%"},
    {"kpi_key": "births", "source_system": "eurostat", "measure_key_pattern": "eurostat:P2425:%"},
]


def good(table: str, day: str) -> dict[str, str]:
    """The entry of a good table."""
    return {"source": "warehouse", "table": table, "state": "good", "reason": "", "last_good": day}


def states(**other: Any) -> list[dict[str, str]]:
    """The states after the build in which A fails."""
    given = {"result": RESULT, "late": LATE, "refused": [], "measures": MEASURES, "today": "2026-12-27"}
    given |= {"before": [good("A", "2026-12-20"), good("B", "2026-12-21"), good("C", "2026-12-20")]}
    return list(importlib.import_module("warehouse.quality.independent").states(**(given | other)))


def words(entries: list[dict[str, str]]) -> str:
    """The states in the words of the issue."""
    said = [f"{e['table']} good" if e["state"] == "good" else f"{e['table']} late: {e['reason']}" for e in entries]
    return "; ".join(said)


def late_kpis(entries: list[dict[str, str]]) -> str:
    """The late KPIs and their number."""
    names = [e["table"].removeprefix("kpi:") for e in entries if e["table"].startswith("kpi:") and e["state"] == "late"]
    return f"{', '.join(names)} late, {len(names)} KPI"


def ended() -> tuple[str, str]:
    """What the build prints and what it keeps, with a block of BDL refused and the real list of KPIs."""
    said = io.StringIO()
    module = importlib.import_module("warehouse.quality.independent")
    with (
        bucket({"_control/state/build.json": [good("A", "2026-12-20"), good("D", "2026-12-19")]}) as files,
        stand_in("warehouse.build_parts.late_tables", read=lambda: LATE),
        mock.patch.object(module, "refused", return_value=REFUSED),
        contextlib.redirect_stdout(said),
    ):
        module.ended(RESULT)
        kept = files.json("_control/state/build.json")
    return said.getvalue().strip(), " | ".join(f"{e['table']} {e['state']} {e['last_good'][:4]}".strip() for e in kept)


def refused(rows: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """The refused blocks of a table with these rows; None: there is no such table."""
    import pyarrow as pa
    from pyiceberg.exceptions import NoSuchTableError

    catalog = mock.MagicMock()
    catalog.table_exists.return_value = rows is not None
    if rows is None:
        catalog.load_table.side_effect = NoSuchTableError("gold.observations_rejected")
    else:
        catalog.load_table.return_value.scan.return_value.to_arrow.return_value = pa.Table.from_pylist(rows)
    with mock.patch("ingestion.common.r2.catalog", return_value=catalog):
        return list(importlib.import_module("warehouse.quality.independent").refused())


def main() -> int:
    """All scenarios of QUAL-002."""
    cases = Cases()
    module = "warehouse.quality.independent"
    cases.same(
        "S-QUAL-002-1",
        "A fails",
        found=lambda: importlib.import_module(module).outcome(RESULT),
        expected="built: C; kept: A, B",
    )
    cases.same(
        "S-QUAL-002-1",
        "nothing fails",
        found=lambda: importlib.import_module(module).outcome({"B": "built", "A": "built"}),
        expected="built: A, B; kept: nothing",
    )
    cases.same(
        "S-QUAL-002-1",
        "it runs at the end of the build",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.independent"),
        expected="warehouse.quality.independent:ended, at: end",
    )
    cases.same(
        "S-QUAL-002-2",
        "A fails",
        found=lambda: words(states()),
        expected="A late: its own error; B late: waits for A; C good",
    )
    cases.same(
        "S-QUAL-002-2",
        "the days of the last good content",
        found=lambda: [entry["last_good"] for entry in states()],
        expected=["2026-12-20", "2026-12-21", "2026-12-27"],
    )
    cases.same(
        "S-QUAL-002-2",
        "a table without an entry before, and names that are not in the list of late tables",
        found=lambda: [(entry["reason"], entry["last_good"]) for entry in states(late={}, before=[])],
        expected=[("its own error", ""), ("waits for a failed table", ""), ("", "2026-12-27")],
    )
    cases.same(
        "S-QUAL-002-2",
        "a table that this build did not touch",
        found=lambda: states(result={}, before=[good("D", "2026-12-19")]),
        expected=[good("D", "2026-12-19")],
    )
    cases.same(
        "S-QUAL-002-2",
        "the end of a build",
        found=ended,
        expected=(
            "built: C; kept: A, B",
            "A late 2026 | B late | C good 2026 | D good 2026 | gus_bdl:P2425 late | kpi:population_density late",
        ),
    )
    cases.same(
        "S-QUAL-002-3",
        "block bdl:P2425 refused",
        found=lambda: late_kpis(states(refused=REFUSED)),
        expected="population_density late, 1 KPI",
    )
    cases.same(
        "S-QUAL-002-3",
        "the entries of the block and of the KPI",
        found=lambda: states(result={}, before=[], refused=REFUSED),
        expected=[
            {"source": "gus_bdl", "table": name, "state": "late", "reason": reason, "last_good": ""}
            for name, reason in (
                ("gus_bdl:P2425", "unit changed"),
                ("kpi:population_density", "waits for gus_bdl:P2425"),
            )
        ],
    )
    cases.same(
        "S-QUAL-002-3",
        "the block is good again",
        found=lambda: states(result={}, before=states(result={}, before=[], refused=REFUSED)),
        expected=[],
    )
    cases.same(
        "S-QUAL-002-3",
        "the list of refused blocks",
        found=lambda: refused(
            [
                {"source_system": "gus_bdl", "block": "P2425", "error": "unit changed"},
                {"source_system": "eurostat", "block": "x", "error": "excluded: no period"},
            ]
        ),
        expected=REFUSED,
    )
    cases.same("S-QUAL-002-3", "no table of refused blocks", found=lambda: refused(None), expected=[])
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
