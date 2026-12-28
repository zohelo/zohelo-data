"""Scenario check of OPER-063: one open alert per cause, which closes itself after the next good run.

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
from ops.proof.worlds.operations_alerts import (
    FIVE,
    SILENT,
    again,
    closed,
    down,
    entry,
    later,
    no_failure,
    on_hold,
    others,
    refused,
    state,
    ten,
)

PROVES = ["ops/notify_failure.py", "ops/alerts/states.py", "ops/alerts/cause.py", ".github/workflows/pipeline.yml"]


def main() -> int:
    """All scenarios of OPER-063."""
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
    cases.same("S-OPER-063-2", "a week later", found=lambda: again("31"), expected="1 issue, 2 dates, 1 added")
    cases.same(
        "S-OPER-063-2", "looked at twice", found=lambda: again("24", "31", "31"), expected="1 issue, 2 dates, 1 added"
    )
    good = state(*[entry(source, day="31", run="700") for source in FIVE])
    some = state(*[entry(source, day="31", run="700") for source in FIVE[:4]], entry("who", SILENT))
    cases.same(
        "S-OPER-063-3", "5 good runs", found=lambda: closed(good), expected="issue closed, link to the run, 0 open"
    )
    cases.same("S-OPER-063-3", "4 good runs", found=lambda: closed(some), expected="issue open, 1 open")
    cases.same(
        "S-OPER-063-3",
        "closed by a person, fails again",
        found=lambda: closed(later(down(*FIVE), "31"), person=True),
        expected="issue closed, 1 open",
    )
    cases.same("S-OPER-063-6", "10 causes", found=ten, expected="10 open alert issues, 10 listed, 10 causes")
    cases.same(
        "S-OPER-063-6",
        "alerts of others stay, old ones close when a run of their source is known",
        found=others,
        expected="4 open, old one closed, causes ['', '', 'access:/api/x']",
    )
    cases.same("S-OPER-063-6", "a publisher on hold", found=on_hold, expected="hold:stat")
    cases.same("S-OPER-063-6", "waiting and ended", found=no_failure, expected="source:fao: the owner")
    cases.same("S-OPER-063-6", "GitHub refuses", found=refused, expected="HTTPError")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
