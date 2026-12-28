"""Scenario check of OPER-005: old run records go, runs without a record are reported.

Written by the architect before the code. Settled here for the coder:

- ops/runs/steps.yaml: "runs.audit: {run: ops.runs.audit:main, when: daily}". ops/runs/audit.py: `main(today="")`,
  "YYYY-MM-DD", else the day of the clock; it answers 0, and 1 when it stopped.
- The day of a record is the folder below _control/runs/, so no record is opened to delete it. Older than 2 years means
  before the same day two years ago. Deleted are only names of the form <day>/<run>-<step>.json.
- Looked at are the runs of pipeline.yml that began on the two days before today, are finished and were not cancelled
  or skipped; not the scheduler ("scheduler: dispatch due runs"), nor a run that began before the oldest record.
  A run has a record when any file of these days begins with its number.
- What it did stands in the job summary and the annotation "run records", in the words "deleted: 1 (2024-12-26),
  kept: 1", "reported: run 81" (with its link) and "stopped: more than half". The alert (ops/alerts/cause.py) has the
  cause "runs:no record"; it is closed when nothing is missing.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import redirect_stdout
import importlib
import io
from pathlib import Path
import re
from typing import Any

import yaml

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["ops/runs/audit.py", "ops/runs/steps.yaml"]
FULL = "full dataflow: landing → bronze → silver → gold → portal"


class Result:
    """One run of the step on 2026-12-27."""

    def __init__(
        self, days: dict[str, int], runs: list[dict[str, Any]] | None = None, more: tuple[str, ...] = ()
    ) -> None:
        files = {
            f"_control/runs/{day}/{n}-bronze.load.json": {"run": str(n)}
            for day, count in days.items()
            for n in range(count)
        }
        store = Memory({**files, **{name: {} for name in more}})
        self.alerts: list[dict[str, Any]] = []
        self.closed: list[str] = []
        printed = io.StringIO()

        def raise_alert(cause: str, what: str, since: str, affected: str, to_do: str, *who: str, **more: str) -> None:
            self.alerts.append({"cause": cause, "text": f"{what} {since} {affected} {to_do}"})

        def close_alert(cause: str, run: str = "") -> None:
            self.closed.append(cause)

        with (
            GitHub(runs=runs),
            store,
            stand_in("ops.alerts.cause", raise_alert=raise_alert, close_alert=close_alert),
            redirect_stdout(printed),
        ):
            self.code = importlib.import_module("ops.runs.audit").main("2026-12-27")
        self.said = printed.getvalue()
        self.left = store.keys("_control/")
        self.opened = [key for name, key in store.asked if name == "GetObject"]
        self.gone = sorted({*files, *more} - set(self.left))

    def has(self, *words: str) -> str:
        """These words when all were printed, else what was printed."""
        return " | ".join(words) if all(word in self.said for word in words) else self.said


def run(number: int, **more: Any) -> dict[str, Any]:
    """A finished run of 26 December."""
    return {"id": number, "display_title": f"Pipeline · nbp · {FULL}", "created_at": "2026-12-26T12:40:00Z", **more}


def deleted(days: dict[str, int], more: tuple[str, ...] = ()) -> str:
    """Which days lost records."""
    result = Result(days, more=more)
    gone = sorted({key.split("/")[2] for key in result.gone})
    return f"{len(result.gone)} gone {gone}, {len(result.left)} left, {len(result.opened)} opened, ends {result.code}"


def reported(*runs: dict[str, Any], days: dict[str, int] | None = None, more: tuple[str, ...] = ()) -> str:
    """The runs that were named, and the alerts."""
    result = Result(days or {"2026-12-20": 1}, list(runs), more)
    named = sorted(set(re.findall(r"reported: run (\d+)", result.said)))
    linked = all(f"/actions/runs/{number}" in result.said + str(result.alerts) for number in named)
    causes = [alert["cause"] for alert in result.alerts]
    text = f"reported: run {', '.join(named)}" if named else "nothing reported"
    return f"{text}; links {linked}; alerts {causes}; closed {result.closed}"


def step() -> str:
    """The line of the step."""
    line = yaml.safe_load(Path("ops/runs/steps.yaml").read_text())["runs.audit"]
    return f"{line['run']} {line['when']}"


def main() -> int:
    """All scenarios of OPER-005."""
    cases = Cases()
    same: Callable[..., bool] = cases.same
    words = "deleted: 1 (2024-12-26), kept: 1"
    same(
        "S-OPER-005-1",
        "today 2026-12-27",
        found=lambda: Result({"2024-12-26": 1, "2024-12-28": 1}).has(words),
        expected=words,
    )
    same(
        "S-OPER-005-1",
        "the files",
        found=lambda: deleted({"2024-12-26": 1, "2024-12-27": 1, "2024-12-28": 1, "2026-12-26": 2}),
        expected="1 gone ['2024-12-26'], 4 left, 0 opened, ends 0",
    )
    same(
        "S-OPER-005-1",
        "more than one page of files",
        found=lambda: deleted({"2024-11-01": 700, "2024-12-26": 500, "2026-01-01": 1300}),
        expected="1200 gone ['2024-11-01', '2024-12-26'], 1300 left, 0 opened, ends 0",
    )
    others = ("_control/health.json", "_control/state/late_tables.json", "_control/runs/2024-12-01/notes.txt")
    same(
        "S-OPER-005-1",
        "other files stay",
        found=lambda: deleted({"2024-12-26": 1, "2026-12-26": 2}, others),
        expected="1 gone ['2024-12-26'], 5 left, 0 opened, ends 0",
    )
    same("S-OPER-005-1", "the daily step", found=step, expected="ops.runs.audit:main daily")
    same(
        "S-OPER-005-2",
        "run 81, finished, no file",
        found=lambda: reported(run(81)),
        expected="reported: run 81; links True; alerts ['runs:no record']; closed []",
    )
    same(
        "S-OPER-005-2",
        "two runs, one alert",
        found=lambda: reported(run(81), run(82, conclusion="failure"), run(83)),
        expected="reported: run 81, 82, 83; links True; alerts ['runs:no record']; closed []",
    )
    same(
        "S-OPER-005-2",
        "every run has its record",
        found=lambda: reported(
            run(81),
            run(8),
            more=("_control/runs/2026-12-27/81-gold.facts.json", "_control/runs/2026-12-26/8-bronze.load.json"),
        ),
        expected="nothing reported; links True; alerts []; closed ['runs:no record']",
    )
    same(
        "S-OPER-005-2",
        "a number that begins the same",
        found=lambda: reported(run(8), more=("_control/runs/2026-12-26/81-bronze.load.json",)),
        expected="reported: run 8; links True; alerts ['runs:no record']; closed []",
    )
    same(
        "S-OPER-005-2",
        "runs that leave none",
        found=lambda: reported(
            run(84, status="in_progress", conclusion=None),
            run(85, conclusion="cancelled"),
            run(86, display_title="Pipeline · eurostat · scheduler: dispatch due runs"),
            run(87, event="schedule", display_title="Pipeline"),
            run(88, created_at="2026-12-20T12:00:00Z"),
        ),
        expected="nothing reported; links True; alerts []; closed ['runs:no record']",
    )
    ends = [run(number, created_at=f"2026-12-{number}T23:50:00Z") for number in (24, 25, 26, 27)]
    same(
        "S-OPER-005-2",
        "only the two days before today",
        found=lambda: reported(*ends),
        expected="reported: run 25, 26; links True; alerts ['runs:no record']; closed []",
    )
    same(
        "S-OPER-005-2",
        "a run from before the first record",
        found=lambda: reported(run(81, created_at="2026-12-25T12:00:00Z"), days={"2026-12-26": 1}),
        expected="nothing reported; links True; alerts []; closed ['runs:no record']",
    )
    many = {"2024-01-01": 600, "2026-12-26": 400}
    same(
        "S-OPER-005-3",
        "600 of 1,000 files too old",
        found=lambda: Result(many).has("stopped: more than half"),
        expected="stopped: more than half",
    )
    same("S-OPER-005-3", "the files", found=lambda: deleted(many), expected="0 gone [], 1000 left, 0 opened, ends 1")
    same(
        "S-OPER-005-3",
        "exactly half",
        found=lambda: deleted({"2024-01-01": 5, "2026-12-26": 5}),
        expected="5 gone ['2024-01-01'], 5 left, 0 opened, ends 0",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
