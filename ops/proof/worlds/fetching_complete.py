"""What the checks of FETCH-012 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from types import SimpleNamespace
from typing import Any

from ops.proof import bdl_load
from ops.proof.files import Files
from ops.proof.store import BUCKETS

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
