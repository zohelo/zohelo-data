"""Scenario check of OPER-015: the line "when" in a steps.yaml starts a step.

Written by the architect before the code. ops/runs/due.py and the files of publishers on hold are described in
.assembly/agreed/ops/runs/due.py. The steps (OPER-003) and the records (OPER-004) are stand-ins here. In ops.yml a job
of its own runs `python -m ops.runs.due` every hour, with the keys of the storage, GITHUB_TOKEN and `issues: write`; the
table of the old tasks stays, and the hour of the new job does not end in its "no schedule table row".
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import UTC, datetime
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any, NamedTuple

import yaml

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["ops/runs/due.py", "ingestion/common/scheduler.py", ".github/workflows/ops.yml"]
OLD = {
    "40 4 * * 1": "expire_snapshots --apply",
    "20 5 * * 1": "orphan_files --delete --min-age-hours 48",
    "30 5 * * 1": "security_alerts apply",
    "40 5 * * 1": "tracker",
    "5 6 * * *": "scheduler_trigger heartbeat",
    "10 6 * * 0": "codeql",
}


class Step(NamedTuple):
    """A step as ops/steps.py gives it."""

    name: str
    run: str
    file: str
    after: str = ""
    when: str = ""
    at: str = ""


class Platform:
    """The steps with their time, what was started, and the records."""

    def __init__(self, ends: dict[str, Any] | None = None, **when: str) -> None:
        self.steps = {name: Step(name, "x:y", "ops/x/steps.yaml", when=time) for name, time in when.items()}
        self.ends = ends or {}
        self.records: list[dict[str, Any]] = []
        self.started: list[str] = []
        self.now = ""

    def ran(self, step: str, start: str, source: str = "platform", result: str = "good") -> Platform:
        """Adds a record."""
        self.records.append(
            {"run": "1", "source": source, "step": step, "start": start, "end": start, "result": result}
        )
        return self

    def look(self, *times: str, when: str = "") -> Platform:
        """The hourly look at each of these times, "<day> <hour>:<minute>" of December 2026 or a whole date."""

        def start(name: str) -> int:
            self.started.append(f"{name} {self.now[11:16]}")
            end = self.ends.get(name, 0)
            if isinstance(end, Exception):
                raise end
            return int(end)

        def record(**given: Any) -> dict[str, Any]:
            result = {"success": "good", "failure": "failed"}[given["status"]]
            # the clock of the proof, because the module may take its times from the real one
            return {"reason": "", **given, "result": result, "start": self.now, "end": self.now}

        def write(item: dict[str, Any]) -> bool:
            self.records.append(item)
            return True

        def records(since: str) -> list[dict[str, Any]]:
            return [item for item in self.records if item["start"][:10] >= since[:10]]

        self.codes = []
        with (
            GitHub(),
            Memory(),
            stand_in("ops.steps", steps=lambda root=None: self.steps, start=start),
            stand_in("ops.runs.record", record=record, write=write, records=records),
            redirect_stdout(io.StringIO()),
        ):
            for time in times:
                day, clock = time.split(" ")
                self.now = f"{day if '-' in day else f'2026-12-{day}'}T{clock}:00Z"
                module = importlib.import_module("ops.runs.due")
                self.codes.append(module.main(when, self.now[:16] + "Z"))
        return self

    def count(self) -> str:
        """How often a step was started."""
        return f"started {len(self.started)} time"


HOURS = [f"{day} {hour:02}:20" for day in (28,) for hour in range(24)]


def recorded() -> str:
    """The record that a start leaves."""
    platform = Platform(**{"storage.lock_check": "daily"}).look("28 05:20")
    return ", ".join(f"{item['source']} {item['step']} {item['result']}" for item in platform.records)


def ended_badly() -> str:
    """Three steps are due; the first says 1, the second breaks off."""
    platform = Platform({"a": 1, "b": ValueError("no such table")}, a="daily", b="daily", c="daily")
    platform.look("28 05:20", "28 06:20")
    results = [f"{item['step']} {item['result']}" for item in platform.records]
    return f"{', '.join(platform.started)}; {', '.join(results)}; ends {platform.codes}"


def on_hold(*sources: str) -> str:
    """The scheduler at the weekly time of five sources, some of them on hold."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    names = ["a", "b", "c", "d", "e"]
    schedule = [{"cron": "40 14 * * 0", "run": "bronze: load"}]
    config = {
        "sources": {name: {"extraction": {"schedule": schedule}} for name in names},
        "platform": {"activities": [], "schedule": []},
    }
    own = {"id": 77, "event": "schedule", "status": "in_progress", "conclusion": None}
    last = {"id": 70, "event": "schedule", "created_at": "2026-12-27T14:17:00Z"}
    holds = {"publisher": "GUS", "since": "2026-12-27", "sources": list(sources)}
    store = Memory({"_control/state/holds/gus.json": holds} if sources else {})
    printed = io.StringIO()
    with GitHub(runs=[{**own, "created_at": "2026-12-27T14:47:00Z"}, last]) as github, store, redirect_stdout(printed):
        now = datetime(2026, 12, 27, 14, 47, tzinfo=UTC)
        code = scheduler.main(config, lambda source, run, config: ["bronze.load"], now)
    line = next(line for line in printed.getvalue().splitlines() if "] scheduler: " in line)
    named = json.loads(line.split("] scheduler: ", 1)[1])["on_hold"]
    reasons = {f'"{item["reason"]}"' for item in named if item["source"] in sources and item["run"] == "bronze: load"}
    of_these = [item for item in github.started() if item["inputs"]["source"] in (sources or names)]
    return (
        f"{len(of_these)} starts, {', '.join(sorted(reasons)) or 'none on hold'}; {len(github.started())} of 5, {code}"
    )


def late_catch_up() -> str:
    """The time of a source on hold passed days ago; the catch-up does not start it either."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    config = {
        "sources": {"a": {"extraction": {"schedule": [{"cron": "40 12 * * 4", "run": "bronze: load"}]}}},
        "platform": {"activities": [], "schedule": []},
    }
    holds = {"publisher": "GUS", "since": "2026-12-27", "sources": ["a"]}
    last = {"id": 70, "event": "schedule", "created_at": "2026-12-27T14:17:00Z"}
    with GitHub(runs=[last]) as github, Memory({"_control/state/holds/gus.json": holds}):
        with redirect_stdout(io.StringIO()):
            now = datetime(2026, 12, 27, 14, 47, tzinfo=UTC)
            scheduler.main(config, lambda source, run, config: ["bronze.load"], now)
        return f"{len(github.started())} starts"


def workflow() -> dict[Any, Any]:
    """ops.yml; its "on" is read as True by the library."""
    return dict(yaml.safe_load(Path(".github/workflows/ops.yml").read_text()))


def picked(cron: str) -> str:
    """What the table of ops.yml starts at this time."""
    step = next(step for step in workflow()["jobs"]["resolve"]["steps"] if step.get("id") == "pick")
    with tempfile.NamedTemporaryFile("r") as out:
        env = {**os.environ, "GITHUB_OUTPUT": out.name, "EVENT": "schedule", "CRON": cron}
        env |= {"INPUT_SCRIPT": "", "INPUT_ARGS": ""}
        ended = subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True, text=True, check=False)
        said = dict(line.split("=", 1) for line in out.read().splitlines())
    return f"{said.get('script', '')} {said.get('args', '')}".strip() if ended.returncode == 0 else "refused"


def old_tasks() -> str:
    """The old tasks that start at another time or with other words."""
    crons = [item["cron"] for item in workflow()[True]["schedule"]]
    other = [task for cron, task in OLD.items() if cron not in crons or picked(cron) != task]
    hourly = [cron for cron in crons if cron.split()[1:] == ["*", "*", "*", "*"]]
    return f"{len(OLD) - len(other)} as before, {len(hourly)} hourly time"


def monday() -> str:
    """What starts on Monday at 05:20."""
    crons = [item["cron"] for item in workflow()[True]["schedule"]]
    return (
        "started Monday 05:20" if "20 5 * * 1" in crons and picked("20 5 * * 1") == OLD["20 5 * * 1"] else "not started"
    )


def job() -> str:
    """The job that looks for steps that are due."""
    jobs = workflow()["jobs"]
    found = [
        job for job in jobs.values() if any("ops.runs.due" in step.get("run", "") for step in job.get("steps", []))
    ]
    if len(found) != 1:
        return f"{len(found)} jobs"
    step = next(step for step in found[0]["steps"] if "ops.runs.due" in step.get("run", ""))
    names = {**found[0].get("env", {}), **step.get("env", {})}
    keys = {"STORAGE_WRITE_ACCESS_KEY", "STORAGE_ENDPOINT_URL", "STORAGE_LAKEHOUSE_BUCKET_NAME", "GITHUB_TOKEN"}
    crons = [item["cron"] for item in workflow()[True]["schedule"]]
    hourly = next((cron for cron in crons if cron.split()[1:] == ["*", "*", "*", "*"]), "")
    apart = "needs" not in found[0] or picked(hourly) != "refused"
    return f"keys {sorted(keys - set(names))}, issues {found[0]['permissions'].get('issues')}, {apart}"


def main() -> int:
    """All scenarios of OPER-015."""
    cases = Cases()
    lock = {"storage.lock_check": "daily"}
    cases.same(
        "S-OPER-015-1",
        "daily, last run yesterday",
        found=lambda: Platform(**lock).ran("storage.lock_check", "2026-12-27T05:20:00Z").look(*HOURS).count(),
        expected="started 1 time",
    )
    cases.same("S-OPER-015-1", "its record", found=recorded, expected="platform storage.lock_check good")
    cases.same(
        "S-OPER-015-1",
        "a bad end",
        found=ended_badly,
        expected="a 05:20, b 05:20, c 05:20; a failed, b failed, c good; ends [1, 0]",
    )
    cases.same(
        "S-OPER-015-1",
        "the other times on a Monday",
        found=lambda: ", ".join(
            Platform(h="hourly", w="weekly", m="monthly", d="after a deploy", p="a pull request")
            .ran("m", "2026-12-01T05:20:00Z")
            .look("28 04:20", "28 05:20", "28 05:50", "28 06:20")
            .started
        ),
        expected="h 04:20, h 05:20, w 05:20, h 06:20",
    )
    cases.same(
        "S-OPER-015-1",
        "after a load",
        found=lambda: ", ".join(
            Platform(x="after a load")
            .ran("bronze.load", "2026-12-28T08:00:00Z", "nbp")
            .look("28 08:20", "28 09:20")
            .ran("bronze.load", "2026-12-28T09:40:00Z", "gus", "failed")
            .look("28 10:20")
            .ran("bronze.load", "2026-12-28T10:40:00Z", "gus")
            .look("28 11:20")
            .started
        ),
        expected="x 08:20, x 11:20",
    )
    cases.same(
        "S-OPER-015-1",
        "after a deploy",
        found=lambda: ", ".join(
            Platform(x="after a deploy", y="daily").look("28 08:20", "28 08:40", when="after a deploy").started
        ),
        expected="x 08:20, x 08:40",
    )
    cases.same(
        "S-OPER-015-1",
        "a time that nobody knows",
        found=lambda: (lambda p: f"{p.started} ends {p.codes}")(Platform(x="fortnightly", y="daily").look("28 08:20")),
        expected="['y 08:20'] ends [1]",
    )
    cases.same(
        "S-OPER-015-2",
        "missed at 05:00, back at 09:00",
        found=lambda: "started " + Platform(**lock).look("28 09:00", "28 10:00").started[0].split()[1],
        expected="started 09:00",
    )
    cases.same(
        "S-OPER-015-2",
        "a weekly step missed on Monday",
        found=lambda: ", ".join(Platform(w="weekly").look("30 09:00", "31 05:20", "2027-01-04 05:20").started),
        expected="w 09:00, w 05:20",
    )
    cases.same(
        "S-OPER-015-3",
        "run on 1 Jan",
        found=lambda: (
            str(
                len(
                    Platform(m="monthly")
                    .ran("m", "2027-01-01T05:20:00Z")
                    .look("2027-01-02 05:20", "2027-01-31 05:20")
                    .started
                )
            )
            + " starts on 2 Jan"
        ),
        expected="0 starts on 2 Jan",
    )
    cases.same(
        "S-OPER-015-3",
        "the next month",
        found=lambda: Platform(m="monthly").ran("m", "2027-01-01T05:20:00Z").look("2027-02-01 05:20").count(),
        expected="started 1 time",
    )
    cases.same(
        "S-OPER-015-4",
        "on hold: 4 sources",
        found=lambda: on_hold("a", "b", "c", "d"),
        expected='0 starts, "publisher on hold"; 1 of 5, 0',
    )
    cases.same("S-OPER-015-4", "nothing on hold", found=on_hold, expected="5 starts, none on hold; 5 of 5, 0")
    cases.same("S-OPER-015-4", "an older time of the source", found=late_catch_up, expected="0 starts")
    cases.same("S-OPER-015-5", "weekly orphan_files", found=monday, expected="started Monday 05:20")
    cases.same("S-OPER-015-5", "the old table", found=old_tasks, expected="6 as before, 1 hourly time")
    cases.same("S-OPER-015-5", "the new job", found=job, expected="keys [], issues write, True")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
