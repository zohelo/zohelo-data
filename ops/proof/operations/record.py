"""Scenario check of OPER-004: every run leaves one record.

Written by the architect before the code. It runs the steps of .github/actions/activity/action.yml from the step with
the id "activity" on, as GitHub does, with stand-ins for the program run.py and for the storage. What it relies on:

- ops/runs/record.py has the functions of .assembly/agreed/ops/runs/record.py. The action is prepared and is not changed
  here: its last step starts `python -m ops.runs.record` as soon as the file exists, also after a failure or a stop.
- The run says nothing to the record itself. ingestion/common/report.py keeps every annotation as one line of JSON in a
  file whose name the action gives in the variable RUN_FACTS; without that variable nothing is kept. The record
  takes from it: files = sum of "appended_files", rows = sum of "rows_added", requests = "total" of the
  annotation "<source> <step> catalog calls", reason = "message" of the annotation "<source> <step> crashed".
- job.status is "success" inside an action even after its step failed (28 Dec 2026), so it is that here in every case.
- The expressions in the action are plain ones: ${{ inputs.x }}, ${{ github.x }}, ${{ runner.temp }},
  ${{ steps.<id>.outcome }}, ${{ steps.<id>.outputs.<name> }}.
- The number of the job stands in the name only when the step runs in several jobs at once (parallel-jobs above 1).
- The day in the address is the day of the start. A reason is the first line of the error, at most 300 characters long.
- A job cannot see who stopped it, so "cancelled" is "stopped by the system" here; OPER-007 finds out about persons.
"""

from __future__ import annotations

import contextlib
from datetime import datetime
import importlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.memory import Memory

PROVES = [".github/actions/activity/action.yml", "ingestion/common/report.py", "ops/runs/record.py"]
ROOT = Path(__file__).resolve().parents[3]
ACTION = ROOT / ".github" / "actions" / "activity" / "action.yml"
LOADED = [
    ["notice", "nbp Bronze from Landing", {"result": "complete", "appended_files": 1, "rows_added": 90}],
    ["notice", "nbp Bronze from Landing", {"result": "complete", "appended_files": 1, "rows_added": 300}],
    ["notice", "nbp bronze.load catalog calls", {"pyiceberg": 12, "duckdb": 0, "total": 12, "ceiling": 5000}],
]
INSTEAD = """import json, os, runpy, sys, time
arguments = sys.argv[1:]
plan = json.loads(os.environ["PROOF_PLAN"])
if arguments[0] == "run.py":
    from ingestion.common.report import annotate
    for level, title, data in plan["says"]:
        annotate(level, title, data)
    time.sleep(1.1)
    sys.exit(plan["ends"])
if arguments[:2] == ["-m", "ops.runs.record"]:
    from ops.proof.memory import Memory
    sys.argv = arguments[1:]
    code = 0
    with Memory() as store:
        if plan["storage"] == "down":
            store.fail("PutObject")
        try:
            runpy.run_module("ops.runs.record", run_name="__main__")
        except SystemExit as end:
            code = end.code or 0
        with open(plan["out"], "w") as file:
            tries = sum(name == "PutObject" for name, _ in store.asked)
            json.dump({"files": {key: json.loads(body) for key, body in store.objects.items()}, "tries": tries}, file)
    sys.exit(code)
"""


class Job:
    """One job of GitHub that runs one step of a source."""

    def __init__(self, status: str = "success", says: list[Any] | None = None, **more: Any) -> None:
        inputs = {"source": "nbp", "activity": "bronze.load", "job-index": "0", "parallel-jobs": "1"}
        self.inputs = {
            **inputs,
            **{name.replace("_", "-"): str(more[name]) for name in more if name not in ("run", "storage")},
        }
        self.status, self.run = status, str(more.get("run", 77))
        self.files: dict[str, dict[str, Any]] = {}
        self.tries, self.printed, self.end, self.last_if = 0, "", 0, ""
        with tempfile.TemporaryDirectory() as folder:
            self._play(Path(folder), says or [], more.get("storage", "up"))

    def _play(self, folder: Path, says: list[Any], storage: str) -> None:
        out = folder / "out.json"
        ends = 0 if self.status == "success" else 1
        plan = {"says": says, "ends": ends, "storage": storage, "out": str(out)}
        (folder / "bin").mkdir()
        (folder / "instead.py").write_text(INSTEAD)
        self._program(folder / "bin" / "python", f'exec "{sys.executable}" "{folder}/instead.py" "$@"')
        self._program(folder / "bin" / "sudo", "exit 0")
        steps = yaml.safe_load(ACTION.read_text(encoding="utf-8"))["runs"]["steps"]
        first = next(i for i, step in enumerate(steps) if step.get("id") == "activity")
        self.last_if = str(steps[-1].get("if", ""))
        known: dict[str, str] = {"job.status": "success", "runner.temp": str(folder)}
        known |= {f"inputs.{name}": value for name, value in self.inputs.items()}
        known |= {
            f"github.{name}": value for name, value in {"run_id": self.run, "sha": "c0de", "run_attempt": "1"}.items()
        }
        kept = {name: os.environ[name] for name in ("HOME", "LANG", "TMPDIR", "VIRTUAL_ENV") if name in os.environ}
        base = {
            **kept,
            "PATH": f"{folder / 'bin'}:{os.environ['PATH']}",
            "PYTHONPATH": str(ROOT),
            "PROOF_PLAN": json.dumps(plan),
            "RUNNER_TEMP": str(folder),
            "GITHUB_ACTIONS": "true",
            "GITHUB_RUN_ID": self.run,
            "GITHUB_SHA": "c0de",
            "GITHUB_ENV": str(folder / "env"),
            "GITHUB_OUTPUT": str(folder / "output"),
            "GITHUB_STEP_SUMMARY": str(folder / "summary"),
        }
        for step in steps[:first]:  # a step before it may note the start
            if "run" in step and "pip install" not in step["run"] and "python-version" not in str(step):
                self._step(step, base, known, folder)
        done = self._step(steps[first], base, known, folder)
        known["steps.activity.outcome"] = {"cancelled": "cancelled"}.get(
            self.status, "success" if done == 0 else "failure"
        )
        self.result_of_step = done
        for step in steps[first + 1 :]:
            if self._wanted(str(step.get("if", "success()"))):
                self.end = self._step(step, base, known, folder)
        if out.exists():
            left = json.loads(out.read_text())
            self.files, self.tries = left["files"], left["tries"]

    def _wanted(self, condition: str) -> bool:
        words = {"always()": True, "success()": self.status == "success", "failure()": self.status == "failure"}
        words["cancelled()"] = self.status == "cancelled"
        return any(value for word, value in words.items() if word in condition)

    def _step(self, step: dict[str, Any], base: dict[str, str], known: dict[str, str], folder: Path) -> int:
        def value(text: Any) -> str:
            return re.sub(r"\$\{\{\s*(.*?)\s*\}\}", lambda found: known.get(found[1], ""), str(text))

        environment = {**base, **self._lines(folder / "env"), **{k: value(v) for k, v in step.get("env", {}).items()}}
        before = self._lines(folder / "output")
        done = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", value(step["run"])],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.printed += done.stdout + done.stderr
        for name, said in self._lines(folder / "output").items():
            if name not in before and step.get("id"):
                known[f"steps.{step['id']}.outputs.{name}"] = said
        return done.returncode

    @staticmethod
    def _lines(path: Path) -> dict[str, str]:
        lines = path.read_text().splitlines() if path.exists() else []
        return dict(line.split("=", 1) for line in lines if "=" in line)

    @staticmethod
    def _program(path: Path, command: str) -> None:
        path.write_text(f"#!/bin/bash\n{command}\n")
        path.chmod(0o755)

    def only(self) -> dict[str, Any]:
        """The one record of the job."""
        if len(self.files) != 1:
            raise AssertionError(f"{len(self.files)} files written\n{self.printed[-900:]}")
        return next(iter(self.files.values()))


def crash(kind: str, message: str) -> list[Any]:
    """What run.py says when a step breaks off."""
    return [["error", "nbp bronze.load crashed", {"error": kind, "message": message, "where": ["load.py:7 load"]}]]


def good() -> str:
    """The record of a run that ended well."""
    job = Job(says=LOADED)
    record = job.only()
    start, end = (datetime.fromisoformat(record[name].replace("Z", "+00:00")) for name in ("start", "end"))
    form = all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", record[name]) for name in ("start", "end"))
    address = next(iter(job.files)).replace(record["start"][:10], "2026-12-27")
    rest = [record[name] for name in ("source", "step", "reason", "requests", "version")]
    took = "start before the step" if form and (end - start).total_seconds() >= 1 else f"{start} to {end}"
    counts = f"files {record['files']}, rows {record['rows']}"
    return f'{address} with result "{record["result"]}", {counts}; {rest}, {took}'


def made(**more: Any) -> dict[str, Any]:
    """The record of the function, for run 77."""
    module = importlib.import_module("ops.runs.record")
    given = {"run": "77", "source": "nbp", "step": "bronze.load", "status": "success"}
    times = {"start": "2026-12-27T23:58:00Z", "end": "2026-12-28T00:03:00Z"}
    found: dict[str, Any] = module.record(**{**given, **times, **more})
    return found


def where(**more: Any) -> str:
    """The address of such a record."""
    return str(importlib.import_module("ops.runs.record").address(made(**more)))


def reason(says: list[Any]) -> str:
    """Result and reason of a failed run."""
    record = Job("failure", says).only()
    return f'result "{record["result"]}", reason "{record["reason"]}"'


def short() -> str:
    """The reason for an error with lines of data and for a very long one."""
    many = len(made(status="failure", error="ValueError: " + "x" * 5000)["reason"])
    text = made(status="failure", error="ValueError: line 17 has 3 fields\n17;Anna Nowak;ul. Prosta 1")["reason"]
    return f"{text}; {'at most 300' if 100 <= many <= 300 else many} characters"


def stopped() -> str:
    """A job that GitHub stopped after its time."""
    return f'result "{Job("cancelled").only()["result"]}"'


def no_storage() -> str:
    """The storage does not answer while the record is written."""
    job = Job(says=LOADED, storage="down")
    warned = re.search(r"^(?:::warning|\[warning\]).*record not written", job.printed, re.MULTILINE)
    run = "good" if job.result_of_step == 0 and job.end == 0 else "changed"
    return f'run stays {run}, warning "{"record not written" if warned else "missing"}", {job.tries} tries'


def second_try() -> str:
    """The storage answers again after two failed tries."""
    module = importlib.import_module("ops.runs.record")
    with Memory() as store, contextlib.redirect_stdout(io.StringIO()):
        store.fail("PutObject", times=2)
        written = module.write(made())
        return f"{written}, {len(store.objects)} file, {len(store.waits)} pauses"


def parallel() -> str:
    """Two jobs of one step in the same run."""
    jobs = [Job(run=78, activity="landing.extract", parallel_jobs=2, job_index=n) for n in (0, 1)]
    return " and ".join(name.rsplit("/", 1)[-1] for job in jobs for name in job.files)


def since() -> str:
    """The kept records from a day on."""
    module = importlib.import_module("ops.runs.record")
    days = {
        "5": "2026-12-26T10:00:00Z",
        "6": "2026-12-27T11:00:00Z",
        "7": "2026-12-27T09:00:00Z",
        "8": "2026-12-25T09:00:00Z",
    }
    records = [made(run=run, start=start, end=start) for run, start in days.items()]
    with Memory({module.address(record): record for record in records}):
        return ", ".join(str(record["run"]) for record in module.records("2026-12-26"))


def quiet_elsewhere() -> str:
    """An annotation outside of the action: nothing is kept and nothing breaks."""
    from ingestion.common import report

    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as printed:
        before = os.getcwd()
        os.chdir(folder)
        try:
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
                report.annotate("notice", "nbp", {"a": 1})
        finally:
            os.chdir(before)
        return f"{len(list(Path(folder).iterdir()))} files, {printed.getvalue().strip()}"


def main() -> int:
    """All scenarios of OPER-004."""
    cases = Cases()
    cases.same(
        "S-OPER-004-1",
        "run 77, 2 files, 390 rows",
        found=good,
        expected='_control/runs/2026-12-27/77-bronze.load.json with result "good", files 2, rows 390; '
        "['nbp', 'bronze.load', '', 12, 'c0de'], start before the step",
    )
    cases.same(
        "S-OPER-004-1",
        "the day is the day of the start",
        found=where,
        expected="_control/runs/2026-12-27/77-bronze.load.json",
    )
    cases.same("S-OPER-004-1", "all records from a day on, the oldest first", found=since, expected="5, 7, 6")
    cases.same(
        "S-OPER-004-1", "an annotation elsewhere", found=quiet_elsewhere, expected='0 files, [notice] nbp: {"a":1}'
    )
    cases.same(
        "S-OPER-004-2",
        "page 503",
        found=lambda: reason(crash("RuntimeError", "page 503")),
        expected='result "failed", reason "page 503"',
    )
    cases.same("S-OPER-004-2", "failed without a text", found=lambda: reason([]), expected='result "failed", reason ""')
    cases.same(
        "S-OPER-004-2",
        "the kind of the error is left out",
        found=lambda: made(status="failure", error="RuntimeError: page 503")["reason"],
        expected="page 503",
    )
    cases.same("S-OPER-004-2", "no line of data", found=short, expected="line 17 has 3 fields; at most 300 characters")
    cases.same("S-OPER-004-3", "cancelled after 180 minutes", found=stopped, expected='result "stopped by the system"')
    cases.same(
        "S-OPER-004-4",
        "4 failed tries",
        found=no_storage,
        expected='run stays good, warning "record not written", 4 tries',
    )
    cases.same("S-OPER-004-4", "the third try succeeds", found=second_try, expected="True, 1 file, 2 pauses")
    cases.same(
        "S-OPER-004-5",
        "job 0 and job 1 of run 78",
        found=parallel,
        expected="78-landing.extract-0.json and 78-landing.extract-1.json",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
