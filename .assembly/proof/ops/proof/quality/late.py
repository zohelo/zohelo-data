"""Scenario check of QUAL-003: late means the publisher has news we do not have, or silence is too long.

Written by the architect before the code. The names of warehouse/quality/late.py are agreed in
.assembly/agreed/warehouse/quality/late.py. What the coder also has to know:

    state()     late from the first day after the limit: 45 days are good, 46 days are late since 1 day. "since" is the
                last day of the allowed silence, so 1 day of lateness is yesterday. reason: "no new data for 50 days,
                the
                limit is 45"; "discontinued"; "replaced by nama_10_x"; "" when good. A mark of the publisher counts
                before the silence. A replaced dataset without a day has "" in "since".
    main()      One entry for every approved entry of the register (ingestion.common.register.entries()) that has a
                source_system and a receipt in Landing. The limit is the "silence" of rhythm.state(). newest is the
                day of the newest receipt: names under 01_landing/<source_system>/snapshot/ in the bucket
                STORAGE_LANDING_BUCKET_NAME end with "__<ingested>.receipt.json", <ingested> as 20261217T124000Z. Only
                list the names (in pages, list_objects_v2), do not open the receipts: every request
                costs. An entry without a stated silence is left out and named in a line that is printed.
                The register may hold "publisher_marks: {<dataset>: <mark>}"; each gives an entry of its own.
                today is the present day in UTC when it is not given.
                It writes FILE to the bucket STORAGE_LAKEHOUSE_BUCKET_NAME with ingestion.common.r2.storage_client().
    steps.yaml  quality.late: {run: "warehouse.quality.late:main", when: daily}
"""

from __future__ import annotations

import importlib
import json
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.store import Store

PROVES = ["warehouse/quality/late.py", "warehouse/quality/steps.yaml"]


def state(newest: str, mark: str = "", today: str = "2026-12-27") -> dict[str, Any]:
    """The state of a source with a limit of 45 days."""
    module = importlib.import_module("warehouse.quality.late")
    return dict(module.state("nbp", newest, 45, today, mark, "a"))


def words(entry: dict[str, Any]) -> str:
    """The state in the words of the issue."""
    if entry["state"] == "late":
        return f'state "late", since {entry["days"]} days'
    return f'state "{entry["state"]}", {entry["since"]}' if entry["state"] == "ended" else str(entry["state"])


def entry(system: str, status: str = "approved", **more: Any) -> dict[str, Any]:
    """One entry of the register with a limit of 45 days."""
    return {"id": system, "status": status, "source_system": system, "releases": "monthly", **more}


def whole_file(store: Store) -> str:
    """The step on a register with a late source, a good one, one without files, a parked one and a marked dataset."""
    limit = {"longest_silence_days": 45}
    entries = [
        entry("late_one", **limit),
        entry("good_one", **limit, publisher_marks={"old_set": "discontinued 2026-06-30"}),
        entry("no_file", **limit),
        entry("parked_one", "parked", **limit),
        entry("no_limit"),
    ]
    for source in ("late_one", "good_one", "parked_one", "no_limit"):
        store.land(source, "a", b"1", ingested="20260601T000000Z")
    store.land("late_one", "b", b"2", ingested="20261107T235900Z")
    store.land("good_one", "b", b"3", ingested="20261226T000000Z")
    module = importlib.import_module("warehouse.quality.late")
    with mock.patch("ingestion.common.register.entries", return_value=entries):
        module.main("2026-12-27")
    kept = json.loads(store.files.get_object(Bucket="lake", Key="_control/state/late.json")["Body"].read())
    return "; ".join(sorted(f"{e['source']} {e['dataset']}: {words(e)}".replace(" :", ":") for e in kept))


def main() -> int:
    """All scenarios of QUAL-003."""
    cases = Cases()
    cases.same(
        "S-QUAL-003-1",
        "50 days, limit 45",
        found=lambda: words(state("2026-11-07")),
        expected='state "late", since 5 days',
    )
    cases.same(
        "S-QUAL-003-1",
        "the whole entry",
        found=lambda: state("2026-11-07"),
        expected={
            "source": "nbp",
            "dataset": "a",
            "state": "late",
            "since": "2026-12-22",
            "days": 5,
            "reason": "no new data for 50 days, the limit is 45",
        },
    )
    cases.same("S-QUAL-003-1", "46 days", found=lambda: state("2026-11-11")["days"], expected=1)
    with Store() as store:
        cases.same(
            "S-QUAL-003-1",
            "the step reads the names of the files",
            found=lambda: whole_file(store),
            expected='good_one old_set: state "ended", 2026-06-30; good_one: good; '
            'late_one: state "late", since 5 days',
        )
    cases.same(
        "S-QUAL-003-1",
        "it runs every day",
        found=lambda: step_line("warehouse/quality/steps.yaml", "quality.late"),
        expected="warehouse.quality.late:main, when: daily",
    )
    cases.same("S-QUAL-003-2", "40 days, limit 45", found=lambda: words(state("2026-11-17")), expected="good")
    cases.same(
        "S-QUAL-003-2",
        "45 days",
        found=lambda: [state("2026-11-12")[name] for name in ("state", "since", "days", "reason")],
        expected=["good", "", 0, ""],
    )
    cases.same(
        "S-QUAL-003-3",
        '"discontinued 2026-06-30"',
        found=lambda: words(state("2026-06-01", "discontinued 2026-06-30")),
        expected='state "ended", 2026-06-30',
    )
    cases.same(
        "S-QUAL-003-3",
        "its reason",
        found=lambda: state("2026-12-26", "discontinued 2026-06-30")["reason"],
        expected="discontinued",
    )
    cases.same(
        "S-QUAL-003-4",
        "replaced by nama_10_x",
        found=lambda: '"' + state("2026-06-01", "replaced by nama_10_x")["reason"] + '"',
        expected='"replaced by nama_10_x"',
    )
    cases.same(
        "S-QUAL-003-4",
        "it is not late",
        found=lambda: words(state("2026-06-01", "replaced by nama_10_x")),
        expected='state "ended", ',
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
