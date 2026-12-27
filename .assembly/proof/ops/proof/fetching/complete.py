"""Scenario check of FETCH-012: a first load is complete only when nothing is missing.

Written by the architect before the code. complete.py has the names agreed in .assembly/agreed/ and uses the state file
of progress.py (FETCH-010). GUS BDL is started on a temporary object store (ops/proof/bdl_load.py). What it relies on:

    the check            is landing.verify of gus_bdl. The listed groups are those of Bdl.shared().subgroups(), the
                         stored ones those of inspect.landing_versions, today the date of today in Warsaw. A source that
                         is not complete is no failure: the result of verify stays what it is today
    the list of names    "missing" in _control/state/parts_gus_bdl.json
    landing.extract      with "initial" or "refresh" in the filter: complete.next_run decides which of the two it is,
                         and the run prints `gus_bdl: run "first load"` or `gus_bdl: run "refresh"`. The names after
                         "initial" only give the order of the first load
    a refresh            is done by job 0; the other jobs of that run end at once with 0
    landing.inspect      goes on to do nothing for "initial" and now also for "refresh"
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from types import SimpleNamespace
from typing import Any

from ops.proof import bdl_load
from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.store import BUCKETS

PROVES = [
    "ingestion/to_landing/patterns/complete.py",
    "ingestion/to_landing/gus_bdl/__init__.py",
    "ingestion/to_landing/gus_bdl/verify.py",
    "ingestion/to_landing/gus_bdl/inspect.py",
]
STATE = "_control/state/parts_gus_bdl.json"
OPTIONS = SimpleNamespace(filter="initial", budget_minutes=300, parallel_jobs=1, job_index=0)


def ran(run: bdl_load.Run) -> str:
    """Which of the two it was, by its words and by its steps."""
    said = re.findall(r'gus_bdl: (run "[^"]+")', run.printed)
    first = "packages" in run.steps
    right = first if said == ['run "first load"'] else not first and "refresh" in run.steps
    if len(said) != 1 or run.code or not right:
        return f"said {said}, steps {run.steps}, code {run.code}"
    return said[0]


def check(files: Files, listed: list[str]) -> str:
    """landing.verify: what it says about completeness; its result must be the one of today."""
    from ingestion.to_landing import gus_bdl

    printed = io.StringIO()
    with bdl_load.api(listed), contextlib.redirect_stdout(printed):
        code = gus_bdl.ACTIVITIES["landing.verify"](OPTIONS)
    line = re.search(r"(not )?complete.*", printed.getvalue())
    return line.group(0) if line and code == 0 else f"code {code}, {printed.getvalue()[-300:]}"


def whole() -> dict[str, str]:
    """2,267 of 2,423, then the rest comes, then a new group is listed."""
    from ingestion.common import r2

    listed, found = bdl_load.groups(2423), {}
    with Files() as files:
        bdl_load.held(files, listed[:2267])
        files.put(r2.archive_key("gus_bdl", "0" * 64, "x.zip"), b"x")
        found["missing"] = check(files, listed)
        names = json.loads(files.read(STATE, BUCKETS[1]))["missing"]
        found["names"] = "all" if names == listed[2267:] else f"{len(names)} names"
        found["goes on"] = ran(bdl_load.start(files, listed, new=["P2268"]))
        found["not yet"] = ran(bdl_load.start(files, listed, new=["P2269"], words="refresh"))
        bdl_load.held(files, listed[2269:])
        r2._receipts.clear()
        found["all"] = check(files, listed)
        kept = json.loads(files.read(STATE, BUCKETS[1]))
        day = kept["complete"]
        found["all"] = found["all"].replace(day, "2027-01-10") if re.fullmatch(r"20\d\d-\d\d-\d\d", day) else str(kept)
        found["next"] = ran(bdl_load.start(files, listed, new=[]))
        other = bdl_load.start(files, listed, new=[], job=2, jobs=3)
        found["other job"] = f"{other.steps} {other.code}"
        kept["complete"] = "2027-01-03"
        files.put(STATE, json.dumps(kept).encode(), BUCKETS[1])
        check(files, listed)
        found["day"] = json.loads(files.read(STATE, BUCKETS[1]))["complete"]
        found["new group"] = (
            check(files, [*listed, "P9999"]) + ", " + ran(bdl_load.start(files, [*listed, "P9999"], new=["P9999"]))
        )
    return found


def words() -> str:
    """complete.py by itself."""
    from ingestion.to_landing.patterns import complete

    printed = io.StringIO()
    with Files(), contextlib.redirect_stdout(printed):
        answers: list[Any] = [complete.next_run("x"), complete.check("x", ["a", "b"], {"b"}, "2027-01-03")]
        answers += [complete.next_run("x"), complete.check("x", ["a", "b"], {"b", "a", "c"}, "2027-01-10")]
        answers += [complete.next_run("x"), printed.getvalue().splitlines()]
    return str(answers)


def looked() -> str:
    """landing.inspect before both: no request."""
    from ingestion.to_landing import gus_bdl

    options = [SimpleNamespace(**{**vars(OPTIONS), "filter": words}) for words in ("initial P0001", "refresh")]
    with Files(), bdl_load.api([]), contextlib.redirect_stdout(io.StringIO()) as printed:
        codes = [gus_bdl.ACTIVITIES["landing.inspect"](one) for one in options]
    return f"{codes} {printed.getvalue()[:100]}"


def main() -> int:
    """All scenarios of FETCH-012."""
    cases = Cases()
    keys = ("missing", "names", "goes on", "not yet", "all", "next", "other job", "day", "new group")
    try:
        found = whole()
    except (Exception, SystemExit) as fault:
        found = dict.fromkeys(keys, f"{type(fault).__name__}: {str(fault)[:200]}")
    cases.same("S-FETCH-012-1", "2,267 of 2,423", found=found["missing"], expected="not complete, 156 names")
    cases.same("S-FETCH-012-1", "the names in the file", found=found["names"], expected="all")
    done = 'complete 2027-01-10, next run "refresh"'
    cases.same("S-FETCH-012-2", "2,423 of 2,423", found=found["all"], expected=done)
    cases.same("S-FETCH-012-2", "the run after it", found=found["next"], expected='run "refresh"')
    cases.same("S-FETCH-012-2", "another job of the refresh", found=found["other job"], expected="[] 0")
    cases.same("S-FETCH-012-2", "the first day stays", found=found["day"], expected="2027-01-03")
    alone = f"['first load', False, 'first load', True, 'refresh', {['not complete, 1 names', done]}]"
    cases.same("S-FETCH-012-2", "complete.py alone", found=words, expected=alone)
    cases.same("S-FETCH-012-2", "inspect", found=looked, expected="[0, 0] ")
    cases.same("S-FETCH-012-3", "156 missing", found=found["goes on"], expected='run "first load"')
    cases.same("S-FETCH-012-3", "the word refresh too early", found=found["not yet"], expected='run "first load"')
    again = 'not complete, 1 names, run "first load"'
    cases.same("S-FETCH-012-3", "a new group is listed", found=found["new group"], expected=again)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
