"""What the checks of OPER-007 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import UTC, datetime
import importlib
import importlib.util
import io
import json
from typing import Any

from ops.proof.github import HOME, GitHub
from ops.proof.memory import Memory

RUN = "full dataflow: landing → bronze → silver → gold → portal"
WORDS = {
    "person": "The run was canceled by @rutkala.",
    "system": "The operation was canceled.",
    "queue": "Canceling since a higher priority waiting request for zohelo-pipeline-build exists",
}
STEPS = ["landing.extract", "bronze.load"]
CONFIG: dict[str, Any] = {
    "sources": {"nbp": {"extraction": {"schedule": [{"cron": "40 12 * * 4", "run": RUN}]}}},
    "platform": {"activities": [], "schedule": []},
}


def github(*ends: str) -> GitHub:
    """GitHub with one run of nbp after Thursday 24 Dec 12:40 for each end, and the two runs of the scheduler."""
    own = {
        "id": 77,
        "event": "schedule",
        "created_at": "2026-12-27T14:47:00Z",
        "status": "in_progress",
        "conclusion": None,
    }
    runs: list[dict[str, Any]] = [own, {"id": 70, "event": "schedule", "created_at": "2026-12-27T14:17:00Z"}]
    made = GitHub()
    for n, end in enumerate(ends):
        conclusion = "cancelled" if end in WORDS else end
        times = {"created_at": f"2026-12-24T1{n + 3}:00:00Z"}
        runs.append({"id": 500 + n, "display_title": f"Pipeline · nbp · {RUN}", "conclusion": conclusion, **times})
        made.jobs[500 + n] = [{"id": 900 + n, "name": "bronze.load", "status": "completed", "conclusion": conclusion}]
        made.answers[f"GET {HOME}/check-runs/{900 + n}/annotations"] = [
            {"annotation_level": "notice", "message": "{}"},
            {"annotation_level": "failure", "message": WORDS.get(end, "Process completed with exit code 1.")},
        ]
    made.runs = GitHub(runs=runs).runs
    return made


def caught_up(*ends: str) -> str:
    """What the scheduler does about the weekly time of 24 Dec after runs with these ends."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    if importlib.util.find_spec("ops.runs"):
        importlib.reload(importlib.import_module("ops.runs.health"))
    printed = io.StringIO()
    with github(*ends) as there, Memory(), redirect_stdout(printed):
        scheduler.main(CONFIG, lambda source, run, config: STEPS, datetime(2026, 12, 27, 14, 47, tzinfo=UTC))
    line = next(line for line in printed.getvalue().splitlines() if "] scheduler: " in line)
    again = json.loads(line.split("] scheduler: ", 1)[1])["caught_up"]
    if len(again) != len(there.started()):
        return f"{len(there.started())} started, {len(again)} told"
    return f"started again, tries used: {again[0]['tries']}" if again else "not started"


def record(run: int, step: str, result: str, day: int, hour: int = 12) -> dict[str, Any]:
    """The record of one step."""
    time = f"2026-12-{day}T{hour}:00:00Z"
    rest = {"files": 0, "rows": 0, "requests": 0, "version": "", "job": None}
    reason = "page 503" if result == "failed" else ""
    return {
        "run": str(run),
        "source": "nbp",
        "step": step,
        "start": time,
        "end": time,
        "result": result,
        "reason": reason,
        **rest,
    }


FAILED = [record(1, "landing.extract", "good", 17), record(1, "bronze.load", "failed", 17)]


def state(*runs: list[dict[str, Any]], kept: bool = False) -> str:
    """The state of the source after these runs; `kept`: each run is known only from the file made before."""
    health = importlib.import_module("ops.runs.health").health
    before = None
    for records in list(runs) if kept else [[item for run in runs for item in run]]:
        before = health(records, [], "2026-12-28T14:47Z", before=before, full={"nbp": STEPS})
    item = next(item for item in before["sources"] if item["step"] == "")
    return f'state "{item["state"]}"' + (f", since {item['since'][:10]}" if item["state"] == "good" else "")


def asked(end: str, *, refused: int = 0) -> str:
    """The answer about one run, and how often GitHub is asked when the question comes twice."""
    module = importlib.reload(importlib.import_module("ops.runs.health"))
    with github(end) as there:
        if refused:
            there.answers[f"GET {HOME}/check-runs/900/annotations"] = refused
        with redirect_stdout(io.StringIO()):
            return f"{module.by_person('500')}, {module.by_person('500')}"


def from_store(end: str) -> str:
    """The file that the scheduler makes when the only record since the last good run says "stopped by the system"."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    importlib.reload(importlib.import_module("ops.runs.health"))
    records = [record(400, "bronze.load", "good", 23), record(500, "bronze.load", "stopped by the system", 24, 13)]
    store = Memory({f"_control/runs/{item['start'][:10]}/{item['run']}-bronze.load.json": item for item in records})
    with github(end, "success"), store, redirect_stdout(io.StringIO()):
        scheduler.main(CONFIG, lambda source, run, config: STEPS, datetime(2026, 12, 24, 14, 47, tzinfo=UTC))
    entries = store.json("_control/health.json")["sources"]
    return str(next(item["state"] for item in entries if item["step"] == ""))
