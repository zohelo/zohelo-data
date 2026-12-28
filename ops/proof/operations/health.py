"""Scenario check of OPER-006: one file with the state of everything.

Written by the architect before the code. It uses ops/runs/health.py by the names of .assembly/agreed/ops/runs/health.py
and starts the scheduler as run.py does: `scheduler.main(config, plan, now)`. After it has started what is due, the
scheduler calls ops.runs.health.main with its own time; an error of the storage never stops it and leaves its answer
as it is.
"""

from __future__ import annotations

from contextlib import redirect_stdout
from datetime import UTC, datetime
import importlib
import io
import json
from typing import Any

from ops.proof.cases import Cases
from ops.proof.github import GitHub
from ops.proof.memory import Memory

PROVES = ["ingestion/common/scheduler.py", "ops/runs/health.py"]
FILE = "_control/health.json"
LINES = "_control/runs.json"
NOW = "2026-12-27T14:47Z"
WEEKLY = {"a": "40 12 * * 4", "b": "40 12 * * 4", "c": "40 12 * * 0"}
LAST_RUNS = (
    "3 gus 2026-12-24T13:58 2026-12-24T13:58 good -; "
    "3 nbp 2026-12-24T12:50 2026-12-24T12:58 failed page 503; "
    "2 nbp 2026-10-05T12:00 2026-10-05T12:00 good -"
)
FULL = "full dataflow: landing → bronze → silver → gold → portal"


def record(end: str, result: str = "good", **more: Any) -> dict[str, Any]:
    """A record of nbp, bronze.load, that ended at this time."""
    number = end[8:10] + end[11:13]
    empty = {"files": 0, "rows": 0, "requests": 0, "version": "", "job": None}
    times = {"start": end, "end": f"{end}:41Z"}
    reason = "" if result == "good" else "page 503"
    return {
        "run": number,
        "source": "nbp",
        "step": "bronze.load",
        "result": result,
        "reason": reason,
        **empty,
        **times,
        **more,
    }


def made(records: list[dict[str, Any]], states: list[dict[str, Any]] | None = None, **more: Any) -> dict[str, Any]:
    """The answer of the function."""
    found: dict[str, Any] = importlib.import_module("ops.runs.health").health(records, states or [], NOW, **more)
    return found


def entry(found: dict[str, Any], source: str = "nbp", step: str = "") -> dict[str, Any]:
    """The one entry of a source and step."""
    entries = [item for item in found["sources"] if (item["source"], item["step"]) == (source, step)]
    if len(entries) != 1:
        raise AssertionError(f"{len(entries)} entries for {source} {step}: {found['sources']}")
    return dict(entries[0])


def good() -> str:
    """The first example; the step has the same state as the source."""
    found = made([record("2026-12-24T12:58")])
    whole, step = entry(found), entry(found, step="bronze.load")
    short = json.dumps({name: whole[name] for name in ("source", "state", "since")}, separators=(",", ":"))
    rest = {name: step[name] for name in ("state", "last_good", "last_failed", "reason", "run")}
    return f"{short} {rest}"


def day(time: str) -> str:
    """For example 24 Dec."""
    return f"{datetime.fromisoformat(time):%d %b}" if time else "never"


def told(found: dict[str, Any]) -> str:
    """State, since when and the last good run, in the words of the issue."""
    item = entry(found)
    return f'state "{item["state"]}", since {day(item["since"])}, last good {day(item["last_good"])}'


def failed(*results: tuple[str, str], split: int = 0) -> str:
    """Runs of nbp in this order; with `split` the first ones stand only in the kept file."""
    records = [record(f"2026-12-{at}T12:58", result) for at, result in results]
    before = made(records[:split]) if split else None
    return told(made(records[split:], before=before))


def stated(*states: dict[str, Any], result: str = "good") -> str:
    """The state of the source with these state files."""
    item = entry(made([record("2026-12-24T12:58", result)], [{"source": "nbp", **state} for state in states]))
    return f'state "{item["state"]}", reason "{item["reason"]}"'


def state_goes() -> str:
    """The state file is gone when the next file is made."""
    before = made([record("2026-12-24T12:58")], [{"source": "nbp", "state": "late", "reason": "newest file refused"}])
    item = entry(made([], before=before))
    return f"{entry(before)['state']}, then {item['state']}{item['reason']} since {day(item['since'])}"


def two_jobs() -> str:
    """Two jobs of one step in one run; the second to end is good."""
    records = [record("2026-12-24T12:50", "failed", run="5", job=1), record("2026-12-24T12:58", run="5", job=0)]
    return str(entry(made(records), step="bronze.load")["state"])


def next_run() -> str:
    """The next run is taken over, and what is not known stays empty."""
    found = made(
        [record("2026-12-24T12:58"), record("2026-12-24T12:58", source="nil")], next_runs={"nbp": "2026-12-31T12:40Z"}
    )
    return f"{entry(found)['next_run']}, '{entry(found, 'nil')['next_run']}'"


def times() -> str:
    """Made at 14:47, the newest record of 14:31."""
    found = made([record("2026-12-27T14:31"), record("2026-12-26T18:00")])
    return json.dumps({name: found[name][11:] for name in ("made", "newest_record")}, separators=(",", ":"))[1:-1]


CONFIG: dict[str, Any] = {
    "sources": {name: {"extraction": {"schedule": [{"cron": "40 14 * * *", "run": FULL}]}} for name in ("a", "b", "c")},
    "platform": {"activities": [], "schedule": []},
}


def scheduled(store: Memory) -> tuple[GitHub, int, str]:
    """A run of the scheduler at 14:47, with three sources that are due."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    own = {"id": 77, "event": "schedule", "status": "in_progress", "conclusion": None}
    last = {"id": 70, "event": "schedule", "created_at": "2026-12-27T14:17:00Z"}
    printed = io.StringIO()
    with GitHub(runs=[{**own, "created_at": "2026-12-27T14:47:00Z"}, last]) as github, store, redirect_stdout(printed):
        now = datetime(2026, 12, 27, 14, 47, tzinfo=UTC)
        code = scheduler.main(CONFIG, lambda source, run, config: ["landing.extract"], now)
    return github, code, printed.getvalue()


def from_store() -> str:
    """The scheduler makes the file from the records and the state files of the parts."""
    late = {"silver.x": {"reason": "own error", "since": "2026-12-27"}}
    records = [record("2026-12-27T14:31", source="a"), record("2026-12-27T14:30", "failed", source="b")]
    records.append(record("2026-12-27T14:30", "failed", source="b2"))
    store = Memory(
        {
            **{f"_control/runs/2026-12-27/{n}-bronze.load.json": item for n, item in enumerate(records)},
            "_control/state/refused/a.json": {"source": "a", "state": "late", "reason": "newest file refused"},
            "_control/state/late_tables.json": late,
            "_control/state/holds/gus.json": {"publisher": "GUS", "since": "2026-12-27", "sources": ["b2", "c"]},
            "_control/state/build_times.json": {"minutes": 25, "each": {"silver.x": 4.1}},
        }
    )
    _, code, _ = scheduled(store)
    found = store.json(FILE)
    states = [f"{item['source']} {item['state']}" for item in found["sources"] if item["step"] == ""]
    return f"{code}, made {found['made']}, {', '.join(sorted(states))}, next {entry(found, 'a')['next_run']}"


def thrifty() -> str:
    """Only the records from the day before the newest known one on are read."""
    before = made([record("2026-12-26T14:31", run="1")])
    days = {number: record(f"2026-12-{number}T09:00", run=str(number)) for number in range(10, 28)}
    files = {f"_control/runs/2026-12-{number}/{number}-bronze.load.json": item for number, item in days.items()}
    store = Memory({**files, FILE: before})
    scheduled(store)
    read = [key for name, key in store.asked if name == "GetObject" and key.startswith("_control/runs/")]
    return f"{len(read)} of {len(files)} read, {entry(store.json(FILE))['last_good']}"


def state_words() -> str:
    """Each source has a failed run and the state of a file; the source as a whole."""
    health = importlib.import_module("ops.runs.health").health
    names = ("late", "waiting", "on hold", "ended")
    states = [{"source": name, "state": name, "reason": f"says {name}"} for name in names]
    states.append({"source": "ended", "state": "late", "reason": "no news"})
    found = health([record("2026-12-24T12:58", "failed", source=name) for name in names], states, "2026-12-27T14:47Z")
    whole = {item["source"]: f"{item['state']} ({item['reason']})" for item in found["sources"] if item["step"] == ""}
    return ", ".join(whole[name] for name in names)


def lines(found: dict[str, Any]) -> str:
    """The entries of runs.json."""
    return "; ".join(
        f"{item['run']} {item['source']} {item['start'][:16]} {item['end'][:16]} {item['result']} "
        f"{item['reason'] or '-'}"
        for item in found["runs"]
    )


def last_runs(*, twice: bool = False) -> str:
    """runs.json of a run with a failed step, a good one, one of another source and one that is too old."""
    runs = importlib.import_module("ops.runs.health").runs
    records = [
        record("2026-10-03T12:00", run="1"),
        record("2026-10-05T12:00", run="2"),
        record("2026-12-24T12:50", run="3", step="landing.extract"),
        record("2026-12-24T12:58", "failed", run="3"),
        record("2026-12-24T12:55", run="3", step="gold.facts"),
        record("2026-12-24T13:58", run="3", source="gus"),
    ]
    parts = [records[:4], records[4:]] if twice else [records]
    found = None
    for part in parts:
        found = runs(part, "2026-12-27T14:47Z", before=found)
    return lines(found or {"runs": []})


def not_started() -> str:
    """The scheduler makes runs.json: one of its weekly sources has not started, one is late by less than a day."""
    scheduler = importlib.import_module("ingestion.common.scheduler")
    weekly = {name: {"extraction": {"schedule": [{"cron": cron, "run": FULL}]}} for name, cron in WEEKLY.items()}
    store = Memory({"_control/runs/2026-12-24/9-bronze.load.json": record("2026-12-24T13:10", source="a")})
    last = {"id": 70, "event": "schedule", "created_at": "2026-12-27T14:17:00Z"}
    with GitHub(runs=[last]), store, redirect_stdout(io.StringIO()):
        now = datetime(2026, 12, 27, 14, 47, tzinfo=UTC)
        config = {"sources": weekly, "platform": {"activities": [], "schedule": []}}
        for _ in range(2):
            scheduler.main(config, lambda source, run, config: ["bronze.load"], now)
    return "; ".join(f"{item['source']} {item['result']} {item['start'][:16]}" for item in store.json(LINES)["runs"])


def late_twice() -> str:
    """A table that is late at two looks, a day apart, while its source runs well."""
    health = importlib.import_module("ops.runs.health").health
    late = [{"source": "nbp", "state": "late", "reason": "newest file refused", "table": "silver.nbp_rates"}]
    first = health([record("2026-12-24T12:58")], late, "2026-12-26T14:47Z")
    second = health([], late, "2026-12-27T14:47Z", before=first)
    third = health([], [], "2026-12-28T14:47Z", before=second)
    found = [next(item for item in made["sources"] if item["step"] == "") for made in (first, second, third)]
    return ", ".join(f"{item['state']} since {item['since'][:10]}" for item in found)


def unreadable() -> str:
    """The storage answers 503 to every reading."""
    old = {"made": "2026-12-27T14:17Z", "newest_record": "", "sources": []}
    store = Memory({FILE: old})
    for request in ("GetObject", "ListObjectsV2"):
        store.fail(request)
    github, code, printed = scheduled(store)
    kept = "unchanged" if json.loads(store.objects[FILE]) == old else "changed"
    warned = "" if "[warning]" in printed else ", no warning"
    return f"health.json {kept}, {len(github.started())} runs started" + warned + (f", ended {code}" if code else "")


def main() -> int:
    """All scenarios of OPER-006."""
    cases = Cases()
    late = {"state": "late", "reason": "newest file refused", "table": "silver.nbp_rates"}
    cases.same(
        "S-OPER-006-1",
        "nbp: good 2026-12-24 12:58",
        found=good,
        expected='{"source":"nbp","state":"good","since":"2026-12-24T12:58Z"} {\'state\': \'good\', '
        "'last_good': '2026-12-24T12:58Z', 'last_failed': '', 'reason': '', 'run': '2412'}",
    )
    cases.same("S-OPER-006-1", "the next run", found=next_run, expected="2026-12-31T12:40Z, ''")
    cases.same(
        "S-OPER-006-1",
        "good since the first good run",
        found=lambda: failed(("10", "good"), ("17", "good"), ("24", "good")),
        expected='state "good", since 10 Dec, last good 24 Dec',
    )
    cases.same("S-OPER-006-1", "one of two jobs failed", found=two_jobs, expected="failed")
    cases.same(
        "S-OPER-006-1",
        "made by the scheduler",
        found=from_store,
        expected="0, made 2026-12-27T14:47Z, a late, b failed, b2 on hold, c on hold, platform late, "
        "next 2026-12-28T14:40Z",
    )
    cases.same(
        "S-OPER-006-1",
        "late at two looks, then good again",
        found=late_twice,
        expected="late since 2026-12-26, late since 2026-12-26, good since 2026-12-24",
    )
    cases.same(
        "S-OPER-006-1",
        "the states of other files",
        found=state_words,
        expected="failed (page 503), waiting (says waiting), on hold (says on hold), ended (says ended)",
    )
    for twice in (False, True):
        cases.same(
            "S-OPER-006-1",
            "the last runs" + ", in two looks" * twice,
            found=lambda twice=twice: last_runs(twice=twice),
            expected=LAST_RUNS,
        )
    cases.same(
        "S-OPER-006-1",
        "a planned run that did not start",
        found=not_started,
        expected="a good 2026-12-24T13:10; b not started 2026-12-24T12:40",
    )
    cases.same("S-OPER-006-1", "only new records are read", found=thrifty, expected="3 of 18 read, 2026-12-27T09:00Z")
    results = (("17", "good"), ("24", "failed"))
    words = 'state "failed", since 24 Dec, last good 17 Dec'
    cases.same("S-OPER-006-2", "good 17 Dec, failed 24 Dec", found=lambda: failed(*results), expected=words)
    cases.same(
        "S-OPER-006-2", "the good run is only in the kept file", found=lambda: failed(*results, split=1), expected=words
    )
    cases.same("S-OPER-006-2", "no new record", found=lambda: failed(*results, split=2), expected=words)
    cases.same(
        "S-OPER-006-2",
        "failed twice",
        found=lambda: failed(("17", "failed"), ("24", "failed"), split=1),
        expected='state "failed", since 17 Dec, last good never',
    )
    cases.same(
        "S-OPER-006-3",
        "run good, table late",
        found=lambda: stated(late),
        expected='state "late", reason "newest file refused"',
    )
    cases.same(
        "S-OPER-006-3",
        "run failed, table late",
        found=lambda: stated(late, result="failed"),
        expected='state "failed", reason "page 503"',
    )
    cases.same(
        "S-OPER-006-3",
        "two states, the worse one counts",
        found=lambda: stated(late, {"state": "failed", "reason": "no file"}),
        expected='state "failed", reason "no file"',
    )
    cases.same("S-OPER-006-3", "the state file is gone", found=state_goes, expected="late, then good since 24 Dec")
    cases.same("S-OPER-006-4", "503", found=unreadable, expected="health.json unchanged, 3 runs started")
    cases.same("S-OPER-006-5", "times", found=times, expected='"made":"14:47Z","newest_record":"14:31Z"')
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
