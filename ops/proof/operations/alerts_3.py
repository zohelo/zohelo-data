"""Scenario check of OPER-062: one open alert per cause, which closes itself after the next good run.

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
from ops.proof.worlds.operations_alerts import FIVE, SILENT, WHOLE, down, entry, one_cause, says, state

PROVES = ["ops/notify_failure.py", "ops/alerts/states.py", "ops/alerts/cause.py", ".github/workflows/pipeline.yml"]


def main() -> int:
    """All scenarios of OPER-062."""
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
    cases.same("S-OPER-062-1", "5 sources", found=lambda: one_cause(down(*FIVE)), expected="1 issue, 5 lines")
    cases.same("S-OPER-062-1", "each error in other words", found=lambda: one_cause(mixed), expected="1 issue, 5 lines")
    cases.same(
        "S-OPER-062-1",
        "a refused address is not a silent server",
        found=lambda: one_cause(down(*FIVE, reason="404 Client Error: Not Found for url: https://stat.example/a")),
        expected="5 issue, 5 lines",
    )
    state(*[entry(source, day="31", run="700") for source in FIVE])
    state(*[entry(source, day="31", run="700") for source in FIVE[:4]], entry("who", SILENT))
    cases.same(
        "S-OPER-062-4",
        SILENT,
        found=lambda: says(down(*FIVE), WHOLE),
        expected=WHOLE,
    )
    cases.same(
        "S-OPER-062-4",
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
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
