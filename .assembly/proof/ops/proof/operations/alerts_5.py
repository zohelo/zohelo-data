"""Scenario check of OPER-064: one open alert per cause, which closes itself after the next good run.

Written by the architect before the code. ops/alerts/cause.py and states.py are described in
.assembly/agreed/ops/alerts, the file of states in .assembly/agreed/ops/runs/health.py. Settled here for the coder:

- `python ops/notify_failure.py --states` makes the open alerts equal to _control/health.json (states.sync of
  health.read). pipeline.yml is prepared and is not changed here: as soon as ops/notify_failure.py knows --states, the
  job `scheduler` runs it after `run.py schedule`, also when that failed, with the variable JOB_STATUS. With
  JOB_STATUS "success" it also closes the alert of the scheduler itself.
- The other ways to start it and their exit codes stay. The scheduler (no RUN_SOURCE, or RUN_NAME "scheduler: dispatch
  due runs") has the cause "platform:scheduler". Any other run whose RUN_SOURCE is a file of ingestion/sources or
  "platform" opens no alert there: the states tell it, and not twice. What ops.yml reports has the cause
  "platform:<RUN_NAME>", for example "platform:heartbeat".
- The text of an alert names each source on its own line that begins with "- ". Days are written "24 Dec".
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.operations_alerts import FIVE, SILENT, command, entry, state

PROVES = ["ops/notify_failure.py", "ops/alerts/states.py", "ops/alerts/cause.py", ".github/workflows/pipeline.yml"]


def main() -> int:
    """All scenarios of OPER-064."""
    cases = Cases()
    state(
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
    state(*[entry(source, day="31", run="700") for source in FIVE])
    state(*[entry(source, day="31", run="700") for source in FIVE[:4]], entry("who", SILENT))
    cases.same(
        "S-OPER-064-1",
        "the command",
        found=lambda: command("--states"),
        expected="ends 0, open: publisher:stat.example",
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
            "S-OPER-064-1",
            words,
            found=lambda o=options, r=run, e=ends: command(*o, source=r[0], name=r[1], jobs=e),
            expected=open_now,
        )
    for then, left in (("success", 0), ("failure", 1)):
        cases.same(
            "S-OPER-064-3",
            f"the scheduler ends with {then}",
            found=lambda t=then: command("--check-jobs", jobs={"scheduler": "failure"}, then=t),
            expected=f"ends 0, open: platform:scheduler, {left} after a {then}",
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
