"""Scenario check of OPER-009: one open alert per cause, which closes itself after the next good run.

Written by the architect before the code. ops/alerts/cause.py is described in .assembly/agreed/ops/alerts/cause.py; the
file of states in .assembly/agreed/ops/runs/health.py. Settled here for the coder:

- `python ops/notify_failure.py --states` makes the open alerts equal to _control/health.json (cause.sync of
  health.read). pipeline.yml is prepared and is not changed here: as soon as ops/alerts/cause.py exists, the job
  `scheduler` runs it after `run.py schedule`, also when that failed, with the variable JOB_STATUS. With JOB_STATUS
  "success" it also closes the alert of the scheduler itself.
- The other ways to start it and their exit codes stay. The scheduler (no RUN_SOURCE, or RUN_NAME "scheduler: dispatch
  due runs") has the cause "platform:scheduler". Any other run whose RUN_SOURCE is a file of ingestion/sources or
  "platform" opens no alert there: the states tell it, and not twice. What ops.yml reports has the cause
  "platform:<RUN_NAME>", for example "platform:heartbeat".
- The text of an alert names each source on its own line that begins with "- ". Days are written "24 Dec".
"""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import copy
import importlib
import io
import json
import os
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.github import HOME, GitHub
from ops.proof.memory import Memory
from ops.proof.workflow import starts, steps, workflow

PROVES = ["ops/notify_failure.py", "ops/alerts/cause.py", ".github/workflows/pipeline.yml"]
FIVE = ("fao", "ilo", "oecd", "undp", "who")
SILENT = "page 503 at stat.example"
TEXT = """stat.example does not answer since 24 Dec. 5 sources keep their last data.
Nobody has to act; the next try is on 31 Dec."""
WHOLE = TEXT.replace("\n", " ")


def entry(source: str, reason: str = "", day: str = "24", run: str = "500", step: str = "") -> dict[str, Any]:
    """The state of one source: failed for this reason, or good."""
    return {
        "source": source,
        "step": step,
        "state": "failed" if reason else "good",
        "since": f"2026-12-{day}T12:58Z",
        "last_good": "2026-12-17T12:58Z" if reason else f"2026-12-{day}T12:58Z",
        "last_failed": f"2026-12-{day}T12:58Z" if reason else "2026-12-24T12:58Z",
        "next_run": "2026-12-31T12:40Z",
        "reason": reason,
        "run": run,
    }


def state(*entries: dict[str, Any]) -> dict[str, Any]:
    """The file of states."""
    return {"made": "2026-12-27T14:47Z", "newest_record": "", "sources": list(entries)}


def down(*sources: str, reason: str = SILENT) -> dict[str, Any]:
    """These sources failed on 24 Dec for one reason."""
    return state(*[entry(source, reason) for source in sources], entry("nbp"))


def later(health: dict[str, Any], day: str) -> dict[str, Any]:
    """The same failures with a newer failed run on that day."""
    new = copy.deepcopy(health)
    for item in new["sources"]:
        if item["reason"]:
            item.update(last_failed=f"2026-12-{day}T12:58Z", run=f"6{day}")
    return new


def cause() -> Any:
    """The module of the issue."""
    return importlib.import_module("ops.alerts.cause")


def lines(github: GitHub) -> str:
    """The open issues and the sources that they list."""
    texts = [github.text(issue) for issue in github.open_issues()]
    named = [line for text in texts for line in text.splitlines() if line.startswith("- ")]
    missing = [source for source in FIVE if not any(source in line for line in named)]
    return f"{len(texts)} issue, {len(named)} lines" + (f", without {missing}" if missing else "")


def one_cause(health: dict[str, Any]) -> str:
    """Issues and lines after one look at the states."""
    with GitHub() as github:
        cause().sync(health)
        return lines(github)


def again(*days: str) -> str:
    """The issues that were ever opened, and the days that the alert names as failed."""
    first = down(*FIVE)
    with GitHub() as github:
        cause().sync(first)
        for day in days:
            github.now = f"2026-12-{day}T14:47:00Z"
            cause().sync(later(first, day))
        issue = github.open_issues()[0]
        told = [day for day in sorted({"24", *days}) if f"{day} Dec" in _failed_days(github, issue)]
        return f"{len(github.issues)} issue, {len(told)} dates, {len(github.comments.get(issue['number'], []))} added"


def _failed_days(github: GitHub, issue: dict[str, Any]) -> str:
    return re.sub(r"next try is on \d+ Dec", "", github.text(issue))


def closed(*healths: dict[str, Any], person: bool = False) -> str:
    """What is left of the alert of five sources after these states."""
    with GitHub() as github:
        cause().sync(down(*FIVE))
        if person:
            github.issues[0]["state"] = "closed"
        for health in healths:
            cause().sync(health)
        ended = [issue for issue in github.issues if issue["state"] == "closed"]
        link = any("/actions/runs/700" in github.text(issue) for issue in ended)
        words = "issue closed" if ended else "issue open"
        return words + (", link to the run" if link else "") + f", {len(github.open_issues())} open"


def text(health: dict[str, Any]) -> str:
    """The only alert as its reader sees it."""
    with GitHub() as github:
        cause().sync(health)
        found = github.open_issues()
        return " ".join(github.text(found[0]).split()) if len(found) == 1 else f"{len(found)} issues"


def says(health: dict[str, Any], *parts: str) -> str:
    """The parts that the alert holds; the whole text when one is missing."""
    whole = text(health)
    return " | ".join(parts) if all(part in whole for part in parts) else whole


def raised(who: str) -> str:
    """The text of an alert that another module raises."""
    with GitHub() as github:
        cause().raise_alert(
            "access:/api/x", "NBP needs your answer", "2026-12-24", "1 source keeps its last data", "write to NBP", who
        )
        return " ".join(github.text(github.open_issues()[0]).split())


def without_key(address: str) -> str:
    """The address as it stands in everything that is sent to GitHub."""
    with GitHub() as github:
        cause().sync(down("fao", reason=f"no rows at {address}"))
        cause().raise_alert("rule:x", f"{address} is empty", "2026-12-24", f"{address}", f"open {address}")
        cause().close_alert("rule:x", address)
        sent = json.dumps(github.sent)
    found = sorted({part.rstrip(".,;") for part in re.findall(r"https://x\.example[^\s\"|)>\\]*", sent)})
    return ", ".join(found)


def on_hold() -> str:
    """The alert of a publisher that is put on hold, and the one that FETCH-006 opens."""
    with GitHub():
        cause().sync(down(*FIVE))
        cause().raise_alert("hold:stat", "stat is on hold", "2026-12-27", "5 sources", "it is asked weekly", "nobody")
        cause().sync(state(*[{**entry(source, "publisher on hold"), "state": "on hold"} for source in FIVE]))
        return ", ".join(item["cause"] for item in cause().open_alerts())


def no_failure() -> str:
    """A source that waits for the owner, and one that has ended."""
    waits = {**entry("fao", "Download the file of 2026 by hand"), "state": "waiting"}
    with GitHub():
        cause().sync(state(waits, {**entry("ilo", "replaced by oecd"), "state": "ended"}))
        return ", ".join(f"{item['cause']}: {item['who']}" for item in cause().open_alerts())


def ten() -> str:
    """Ten problems, one of them already known; then the list."""
    problems = [entry(f"source{n}", f"table {n} has no rows", step=step) for n in range(9) for step in ("", "x")]
    health = state(*problems, *[entry(source, SILENT) for source in FIVE], entry("nbp"))
    with GitHub() as github:
        for _ in range(2):
            cause().sync(health)
        listed = cause().open_alerts()
        count = len(github.open_issues())
        complete = {"cause", "what", "since", "affected", "to_do", "who", "number"} <= set(listed[0])
        named = len({item["cause"] for item in listed})
    return f"{count} open alert issues, {len(listed)} listed, {named} causes" + ("" if complete else ", fields missing")


def others() -> str:
    """Alerts of other modules, of a person and of the old kind when every source is good."""
    old = {"title": "Pipeline failed: nbp · bronze: load", "labels": ["alert"], "number": 7}
    hand = {"title": "Look at the portal", "labels": ["alert"], "number": 8}
    plain = {"title": "Pipeline failed: a plan", "labels": ["task"], "number": 9}
    with GitHub(issues=[old, hand, plain]) as github:
        cause().raise_alert("access:/api/x", "The access key ends", "2026-12-24", "1 source", "make a new key")
        cause().sync(state(entry("nbp")))
        names = [issue["title"] for issue in github.open_issues()]
        listed = [item["cause"] for item in cause().open_alerts()]
    return f"{len(names)} open, old one {'open' if old['title'] in names else 'closed'}, causes {listed}"


def refused() -> str:
    """GitHub refuses to open the alert."""
    with GitHub() as github:
        github.answers[f"POST {HOME}/issues"] = 403
        try:
            cause().sync(down(*FIVE))
        except Exception as error:
            return type(error).__name__
    return "nothing said"


def command(*options: str, source: str = "", name: str = "", jobs: dict[str, str] | None = None, then: str = "") -> str:
    """The command as the workflow runs it: its end and the alerts that are open afterwards."""
    module = importlib.import_module("ops.notify_failure")
    store = Memory({"_control/health.json": down(*FIVE)})
    env = {"RUN_SOURCE": source, "RUN_NAME": name, "GITHUB_EVENT_NAME": "schedule"}
    printed = io.StringIO()
    with GitHub(runs=[{"id": 77}]) as github, store, mock.patch.dict(os.environ, env):
        github.jobs[77] = [
            {"id": n, "name": name, "status": "completed", "conclusion": end}
            for n, (name, end) in enumerate((jobs or {}).items())
        ]
        with redirect_stdout(printed), redirect_stderr(printed):
            try:
                code = module.main(list(options))
            except SystemExit as error:
                code = error.code
            names = [item["cause"] for item in cause().open_alerts()]
            if then:
                store.put("_control/health.json", state(entry("nbp")))
                with mock.patch.dict(os.environ, {"JOB_STATUS": then}):
                    module.main(["--states"])
                names.append(f"{len(github.open_issues())} after a {then}")
        return f"ends {code}, open: {', '.join(names) or 'none'}"


def scheduled() -> str:
    """The step of the scheduler that makes the alerts."""
    jobs = workflow("pipeline.yml")["jobs"]["scheduler"]
    runs = [step.get("run", "") for step in jobs["steps"]]
    [step] = steps("pipeline.yml", "notify_failure.py --states")
    after = step["job"]["name"] == "scheduler" and runs.index(step["run"]) > next(
        n for n, words in enumerate(runs) if "run.py schedule" in words
    )
    token = "github.token" in json.dumps({**jobs.get("env", {}), **step.get("env", {})})
    rights, status = jobs["permissions"].get("issues"), "job.status" in json.dumps(step.get("env"))
    return f"{', '.join(starts(step)) or 'nothing'}; after {after}, {step.get('if')}, {rights}, {token}, {status}"


def main() -> int:
    """All scenarios of OPER-009."""
    cases = Cases()
    mixed = state(
        *[
            entry(source, reason)
            for source, reason in zip(
                FIVE,
                (
                    SILENT,
                    "503 Server Error: Service Unavailable for url: https://stat.example/a",
                    "HTTPSConnectionPool(host='stat.example', port=443): Read timed out.",
                    "HTTPSConnectionPool(host='stat.example', port=443): Max retries exceeded with url: /b",
                    "504 Server Error: Gateway Time-out for url: https://stat.example/c?page=2",
                ),
                strict=True,
            )
        ]
    )
    cases.same("S-OPER-009-1", "5 sources", found=lambda: one_cause(down(*FIVE)), expected="1 issue, 5 lines")
    cases.same("S-OPER-009-1", "each error in other words", found=lambda: one_cause(mixed), expected="1 issue, 5 lines")
    cases.same(
        "S-OPER-009-1",
        "a refused address is not a silent server",
        found=lambda: one_cause(down(*FIVE, reason="404 Client Error: Not Found for url: https://stat.example/a")),
        expected="5 issue, 5 lines",
    )
    cases.same("S-OPER-009-2", "a week later", found=lambda: again("31"), expected="1 issue, 2 dates, 1 added")
    cases.same(
        "S-OPER-009-2", "looked at twice", found=lambda: again("24", "31", "31"), expected="1 issue, 2 dates, 1 added"
    )
    good = state(*[entry(source, day="31", run="700") for source in FIVE])
    some = state(*[entry(source, day="31", run="700") for source in FIVE[:4]], entry("who", SILENT))
    cases.same(
        "S-OPER-009-3", "5 good runs", found=lambda: closed(good), expected="issue closed, link to the run, 0 open"
    )
    cases.same("S-OPER-009-3", "4 good runs", found=lambda: closed(some), expected="issue open, 1 open")
    cases.same(
        "S-OPER-009-3",
        "closed by a person, fails again",
        found=lambda: closed(later(down(*FIVE), "31"), person=True),
        expected="issue closed, 1 open",
    )
    cases.same(
        "S-OPER-009-4",
        SILENT,
        found=lambda: says(down(*FIVE), WHOLE),
        expected=WHOLE,
    )
    cases.same(
        "S-OPER-009-4",
        "one source with a fault of its own",
        found=lambda: says(
            down("fao", reason="table silver.fao_a has no rows"),
            "table silver.fao_a has no rows",
            "since 24 Dec.",
            "1 source keeps its last data.",
            "The maintainer has to act",
        ),
        expected="table silver.fao_a has no rows | since 24 Dec. | 1 source keeps its last data. | "
        "The maintainer has to act",
    )
    for who, words in (
        ("the owner", "The owner has to act: write to NBP."),
        ("maintainer", "The maintainer has to act: write to NBP."),
        ("nobody", "Nobody has to act; write to NBP."),
    ):
        whole = f"NBP needs your answer since 24 Dec. 1 source keeps its last data. {words}"
        cases.same(
            "S-OPER-009-4",
            f"who: {who}",
            found=lambda who=who, whole=whole: whole if whole in raised(who) else raised(who),
            expected=whole,
        )
    for address, hidden in (
        ("https://x.example/a?key=abc123", "https://x.example/a?key=***"),
        ("https://x.example/a?page=2&api_key=abc123", "https://x.example/a?page=2&api_key=***"),
        ("https://x.example/a?token=abc123&page=2", "https://x.example/a?token=***&page=2"),
    ):
        cases.same("S-OPER-009-5", address, found=lambda a=address: without_key(a), expected=hidden)
    cases.same("S-OPER-009-6", "10 causes", found=ten, expected="10 open alert issues, 10 listed, 10 causes")
    cases.same(
        "S-OPER-009-6",
        "alerts of others stay, old ones close",
        found=others,
        expected="3 open, old one closed, causes ['', 'access:/api/x']",
    )
    cases.same("S-OPER-009-6", "a publisher on hold", found=on_hold, expected="hold:stat")
    cases.same("S-OPER-009-6", "waiting and ended", found=no_failure, expected="source:fao: the owner")
    cases.same("S-OPER-009-6", "GitHub refuses", found=refused, expected="HTTPError")
    cases.same(
        "S-OPER-009-1",
        "the command",
        found=lambda: command("--states"),
        expected="ends 0, open: publisher:stat.example",
    )
    cases.same(
        "S-OPER-009-1",
        "the workflow",
        found=scheduled,
        expected="python ops/notify_failure.py --states; after True, always(), write, True, True",
    )
    jobs = {"landing.extract · 1": "failure", "bronze.load": "success"}
    check = ("--check-jobs",)
    clock = ("platform", "scheduler: dispatch due runs")
    for words, options, run, ends, open_now in (
        ("a hidden failure of a source", check, ("nbp", "landing: extract"), jobs, "ends 1, open: none"),
        ("a failure of a source", check, ("nbp", "bronze: load"), {"bronze.load": "failure"}, "ends 0, open: none"),
        (
            "a failure of the platform",
            check,
            ("platform", "gold: facts"),
            {"gold.facts": "failure"},
            "ends 0, open: none",
        ),
        ("a failure of the scheduler", check, ("", ""), {"scheduler": "failure"}, "ends 0, open: platform:scheduler"),
        ("the scheduler by the clock", check, clock, {"scheduler": "failure"}, "ends 0, open: platform:scheduler"),
        ("a failure of ops.yml", (), ("ops", "tracker"), {}, "ends 0, open: platform:tracker"),
        ("a failure of the count", (), ("scheduler", "heartbeat"), {}, "ends 0, open: platform:heartbeat"),
        ("a failure of the scan", (), ("codeql", "weekly scan"), {}, "ends 0, open: platform:weekly scan"),
    ):
        cases.same(
            "S-OPER-009-1",
            words,
            found=lambda o=options, r=run, e=ends: command(*o, source=r[0], name=r[1], jobs=e),
            expected=open_now,
        )
    for then, left in (("success", 0), ("failure", 1)):
        cases.same(
            "S-OPER-009-3",
            f"the scheduler ends with {then}",
            found=lambda t=then: command("--check-jobs", jobs={"scheduler": "failure"}, then=t),
            expected=f"ends 0, open: platform:scheduler, {left} after a {then}",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
