"""Scenario check of OPER-017: the two workflows no longer start the old tools.

Written by the architect before the code. Settled here for the coder:

- ops/runs/linked_issue.py has `main() -> int` with the rules of `pr_check` in ops/backlog_sync.py, which stays as it is
  until its own removal: the same words that link an issue, an open issue of type Task or Bug without the label
  verify-only, none needed for Dependabot. It reads GITHUB_EVENT_PATH, GITHUB_REPOSITORY and GITHUB_TOKEN, asks GitHub
  with the library `requests`, and does not import backlog_sync. The step "Linked task" of dev.yml starts it.
- The steps with "when: a pull request" are started by ops/runs/pull_request.py (.assembly/agreed/ops/runs/): one step
  of the job `check` in dev.yml runs `python -m ops.runs.pull_request`, without any `secrets.` around it.
- In ops.yml the lines of the two old tools leave the table, their times leave `schedule`, and what was there only for
  them (tokens, two checkouts, the own job of the release notes) goes with them.
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, NamedTuple
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.github import HOME, GitHub
from ops.proof.stand_in import stand_in

PROVES = [
    "ops/runs/linked_issue.py",
    "ops/runs/pull_request.py",
    ".github/workflows/ops.yml",
    ".github/workflows/dev.yml",
]
FOLDER = Path(".github/workflows")
TASKS = {
    "40 4 * * 1": "expire_snapshots --apply",
    "20 5 * * 1": "orphan_files --delete --min-age-hours 48",
    "30 5 * * 1": "security_alerts apply",
    "40 5 * * 1": "tracker",
    "5 6 * * *": "scheduler_trigger heartbeat",
    "10 6 * * 0": "codeql",
}
TASK = {"number": 12, "state": "open", "type": {"name": "Task"}, "labels": []}


class Step(NamedTuple):
    """A step as ops/steps.py gives it."""

    name: str
    run: str
    file: str = "ops/x/steps.yaml"
    after: str = ""
    when: str = ""
    at: str = ""


def workflow(name: str) -> dict[Any, Any]:
    """A workflow; its "on" is read as True by the library."""
    return dict(yaml.safe_load((FOLDER / name).read_text()))


def search() -> str:
    """The old tools in the two workflows."""
    words = r"backlog_sync|release_notes|\bops[./]project\b|script == 'project'"
    text = "".join((FOLDER / name).read_text() for name in ("ops.yml", "dev.yml"))
    return f"{len(re.findall(words, text))} matches"


def linked(body: str | None, author: str = "somebody", **issue: Any) -> str:
    """The answer to a pull request with this text; issue 12 is an open Task but for what `issue` changes."""
    github = GitHub()
    answer = {**TASK, **issue}
    github.answers[f"GET {HOME}/issues/12"] = answer
    github.answers[f"GET {HOME}/issues/13"] = {**TASK, "number": 13, "state": "closed"}
    github.answers["GET /repos/zohelo/zohelo-bi/issues/12"] = {**TASK, "state": "closed"}
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump({"pull_request": {"body": body, "user": {"login": author}}}, file)
        file.flush()
        printed = io.StringIO()
        with (
            github,
            mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": file.name}),
            redirect_stdout(printed),
            redirect_stderr(printed),
        ):
            code = importlib.import_module("ops.runs.linked_issue").main()
    if code:
        return "refused" if "Closes #" in printed.getvalue() else "refused without a word"
    return "passes"


def starts_it() -> str:
    """The step of the check that asks for the linked issue."""
    steps = workflow("dev.yml")["jobs"]["check"]["steps"]
    found = [step for step in steps if "ops.runs.linked_issue" in step.get("run", "")]
    return f"{len(found)} step, {'with' if found and 'GITHUB_TOKEN' in found[0].get('env', {}) else 'without'} its key"


def picked(cron: str) -> str:
    """What the table of ops.yml starts at this time."""
    step = next(step for step in workflow("ops.yml")["jobs"]["resolve"]["steps"] if step.get("id") == "pick")
    with tempfile.NamedTemporaryFile("r") as out:
        env = {**os.environ, "GITHUB_OUTPUT": out.name, "EVENT": "schedule", "CRON": cron}
        env |= {"INPUT_SCRIPT": "", "INPUT_ARGS": ""}
        ended = subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True, text=True, check=False)
        said = dict(line.split("=", 1) for line in out.read().splitlines())
    return f"{said.get('script', '')} {said.get('args', '')}".strip() if ended.returncode == 0 else ""


def week() -> str:
    """The timed tasks of a week, each at its old time with its old words, and no other."""
    crons = [item["cron"] for item in workflow("ops.yml")[True]["schedule"]]
    tasks = {cron: task for cron in crons if (task := picked(cron))}
    jobs = workflow("ops.yml")["jobs"]
    runs = [job for job in jobs.values() for step in job.get("steps", []) if "ops/$SCRIPT.py" in step.get("run", "")]
    codeql = [job for job in jobs.values() if "script == 'codeql'" in str(job.get("if"))]
    if len(runs) != 1 or len(codeql) != 1:
        return f"{len(runs)} jobs for the programs, {len(codeql)} for the scan"
    left_out = re.findall(r"script != '(\w+)'", str(runs[0].get("if")))
    lost = [task for task in TASKS.values() if task.split()[0] in left_out and task != "codeql"]
    return f"{len(tasks)} with a record" if tasks == TASKS and not lost else f"{len(tasks)} tasks: {tasks}"


def tokens() -> str:
    """The programs that need a key of their own still get it."""
    text = (FOLDER / "ops.yml").read_text()
    needed = ("tracker", "security_alerts", "scheduler_trigger", "check_credentials", "gold_keys")
    lost = [name for name in needed if f"script == '{name}'" not in text]
    return f"{len(lost)} without its key {lost or ''}".strip()


def in_the_check(ends: dict[str, Any]) -> str:
    """The end of the check and its summary, for steps that answer this; one more step has another time."""
    names = {name: Step(name, f"zz_part:{name.replace('.', '_')}", when="a pull request") for name in ends}
    names["other"] = Step("other", "zz_part:other", when="daily")
    started: list[str] = []

    def function(name: str) -> Any:
        def run() -> Any:
            started.append(name)
            end = ends.get(name)
            if isinstance(end, Exception):
                raise end
            return end

        return run

    with tempfile.TemporaryDirectory() as folder:
        summary = Path(folder) / "summary"
        functions = {name.replace(".", "_"): function(name) for name in names}
        with (
            stand_in("ops.steps", steps=lambda root=None: names),
            stand_in("zz_part", **functions),
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary)}),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            code = importlib.import_module("ops.runs.pull_request").main()
        said = summary.read_text() if summary.exists() else ""
    texts = [end for name, end in ends.items() if isinstance(end, str) and end in said and name in said]
    return f"summary: {', '.join(texts) or 'nothing'}; started {', '.join(started)}; ends {code}"


def without_keys() -> str:
    """The step of the check that starts them, and the keys of production around it."""
    whole = workflow("dev.yml")
    job = whole["jobs"]["check"]
    found = [step for step in job["steps"] if "ops.runs.pull_request" in step.get("run", "")]
    if len(found) != 1:
        return f"{len(found)} steps"
    around = [whole.get("env", {}), job.get("env", {}), found[0]]
    return f"1 step, {'a key' if 'secrets.' in str(around) else 'no key'}, {found[0].get('if', 'always')}"


def main() -> int:
    """All scenarios of OPER-017."""
    cases = Cases()
    cases.same("S-OPER-017-1", "search", found=search, expected="0 matches")
    cases.same("S-OPER-017-2", "no issue", found=lambda: linked("Better words. See #12."), expected="refused")
    cases.same("S-OPER-017-2", "no text at all", found=lambda: linked(None), expected="refused")
    cases.same("S-OPER-017-2", "closed issue", found=lambda: linked("Closes #13"), expected="refused")
    cases.same("S-OPER-017-2", "open issue", found=lambda: linked("Closes #12"), expected="passes")
    cases.same("S-OPER-017-2", "an issue that is not there", found=lambda: linked("Closes #999"), expected="refused")
    cases.same(
        "S-OPER-017-2", "the second one is open", found=lambda: linked("Fixes #13, fixes: #12"), expected="passes"
    )
    cases.same("S-OPER-017-2", "a bug", found=lambda: linked("resolves #12", type={"name": "Bug"}), expected="passes")
    cases.same(
        "S-OPER-017-2",
        "a larger piece of work",
        found=lambda: linked("Closes #12", type={"name": "Epic"}),
        expected="refused",
    )
    cases.same("S-OPER-017-2", "without a type", found=lambda: linked("Closes #12", type=None), expected="refused")
    cases.same(
        "S-OPER-017-2",
        "another pull request",
        found=lambda: linked("Closes #12", pull_request={"url": "x"}),
        expected="refused",
    )
    cases.same(
        "S-OPER-017-2",
        "an issue that is only looked at",
        found=lambda: linked("Closes #12", labels=[{"name": "verify-only"}]),
        expected="refused",
    )
    cases.same(
        "S-OPER-017-2",
        "closed in another repository",
        found=lambda: linked("Closes zohelo/zohelo-bi#12"),
        expected="refused",
    )
    cases.same(
        "S-OPER-017-2", "an update by Dependabot", found=lambda: linked("", "dependabot[bot]"), expected="passes"
    )
    cases.same("S-OPER-017-2", "in dev.yml", found=starts_it, expected="1 step, with its key")
    cases.same("S-OPER-017-3", "6 tasks", found=week, expected="6 with a record")
    cases.same("S-OPER-017-3", "their keys", found=tokens, expected="0 without its key")
    cases.same(
        "S-OPER-017-4",
        'step returns "2 changed"',
        found=lambda: in_the_check({"storage.changed": "2 changed"}),
        expected="summary: 2 changed; started storage.changed; ends 0",
    )
    cases.same(
        "S-OPER-017-4",
        "one breaks off, one answers 1",
        found=lambda: in_the_check({"a": ValueError("no table"), "b.c": 1, "d": "3 rows", "e": None}),
        expected="summary: 3 rows; started a, b.c, d, e; ends 1",
    )
    cases.same(
        "S-OPER-017-4",
        "one answers 1",
        found=lambda: in_the_check({"a": None, "b": 1}),
        expected="summary: nothing; started a, b; ends 1",
    )
    cases.same(
        "S-OPER-017-4",
        "nothing to say",
        found=lambda: in_the_check({"a": None, "b": 0}),
        expected="summary: nothing; started a, b; ends 0",
    )
    cases.same("S-OPER-017-4", "in dev.yml", found=without_keys, expected="1 step, no key, always")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
