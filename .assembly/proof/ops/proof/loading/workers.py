"""Scenario check of LOAD-004: a load with thousands of files ends by itself.

Written by the architect before the code. It uses ingestion/common/workers.py with the names agreed in .assembly/agreed/
and really stops workers. The two loads of GUS are started with ops/proof/entity_load.py, which stands in for the
workers. What it relies on besides the agreed names:

    when a worker stops     run() prints "<item>: worker stopped by signal 11" each time; a worker that ends with a
                            number instead is "worker stopped with code 3" and "worker stopped twice (code 3)"
    the other items         of the same moment are not counted as stopped; each item is done once
    the loads               give a name that identifies the file as the item (an item is a key of the answer, so it
                            cannot be a dict) and call their function `work` for it inside the worker. They may call
                            run() for one portion after the other, so that loaded files are committed in between
    a file with STOPPED     goes to the list of refused files through bf.record_rejections, with that reason
    another error of work   stays what it is today: the file is failed, not refused, and the next run takes it again
"""

from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import signal
import tempfile
import time
from typing import Any

from ops.proof.cases import Cases

PROVES = [
    "ingestion/common/workers.py",
    "ingestion/to_bronze/gus_dbw/entities.py",
    "ingestion/to_bronze/gus_bdl/entities.py",
]
MARK = "new"  # the check sets another value in its own process only


def dies(item: str) -> str:
    """File 42 stops its worker, every other one is loaded."""
    if item == "file 42":
        os.kill(os.getpid(), signal.SIGSEGV)
    time.sleep(0.01)
    return f"{item} loaded"


def leaves(item: str) -> str:
    """The worker ends by itself in the middle of the work."""
    if item == "b":
        os._exit(3)
    return item


def once(item: str) -> str:
    """Stops the worker only the first time; the file with the name after | remembers it."""
    name, _, mark = item.partition("|")
    if name == "b" and not Path(mark).exists():
        Path(mark).write_text("stopped once", encoding="utf-8")
        os.kill(os.getpid(), signal.SIGKILL)
    return name


def fails(item: str) -> str:
    """The work itself ends with an error."""
    if item == "b":
        raise ValueError("no such column: x")
    return item


def marked(item: str) -> str:
    """The value of MARK in the worker: a copied process has the one of the check."""
    return MARK


def number(item: str) -> int:
    """The process that does the work."""
    time.sleep(0.05)
    return os.getpid()


def slow(item: str) -> str:
    """Takes a while."""
    time.sleep(0.4)
    return item


def run(work: Any, items: list[str], workers: int = 4, deadline: float | None = None) -> tuple[dict[str, Any], str]:
    """The answer of the workers and what was printed."""
    from ingestion.common import workers as program

    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        found = program.run(work, items, workers, deadline)
    return found, printed.getvalue()


def hundred() -> str:
    """100 files, the worker of file 42 is stopped."""
    names = [f"file {n}" for n in range(1, 101)]
    found, printed = run(dies, names)
    good = {name: answer for name, answer in found["done"].items() if answer == f"{name} loaded"}
    others = set(names) - set(good) - set(found["refused"])
    if others or found["left"]:
        return f"without a result: {sorted(others)}, left {found['left']}"
    named = [line for line in printed.splitlines() if "file 42: worker stopped by signal 11" in line]
    words = "file 42, worker stopped by signal 11" if len(named) == 2 else f"printed {printed!r}"
    return f"{len(good)} loaded, failed: {words}"


def refused(work: Any) -> str:
    """The reason of the only refused item among a, b, c."""
    found, _ = run(work, ["a", "b", "c"], 2)
    if set(found["done"]) != {"a", "c"} or found["left"]:
        return str(found)
    return f"{found['refused']}"


def alone() -> str:
    """A worker that stops only once: the item is loaded at the second try."""
    with tempfile.TemporaryDirectory() as folder:
        items = [f"{name}|{folder}/mark" for name in ("a", "b", "c")]
        found, _ = run(once, items, 2)
    return f"{sorted(found['done'].values())}, refused {len(found['refused'])}"


def fresh() -> str:
    """The workers start with a new copy of every program, and that is what the name says."""
    from ingestion.common import workers as program

    global MARK
    MARK = "copied"
    try:
        found, _ = run(marked, ["a", "b"], 2)
    finally:
        MARK = "new"
    values = set(found["done"].values())
    return f'"{program.START_METHOD}"' if values == {"new"} else f"workers are {values}"


def few() -> bool:
    """Three workers do twelve items: never a fourth process, because every one needs its part of the memory."""
    found, _ = run(number, [str(n) for n in range(12)], 3)
    return len(found["done"]) == 12 and 1 < len(set(found["done"].values())) <= 3


def out_of_time() -> str:
    """The time ends while some items wait: they are left, begun ones are finished."""
    items = [str(n) for n in range(40)]
    found, _ = run(slow, items, 2, time.monotonic() + 4)
    done, left = set(found["done"]), set(found["left"])
    if done & left or done | left != set(items) or found["refused"]:
        return str(found)
    over, _ = run(slow, ["a"], 2, time.monotonic() - 1)
    return "some done, the others left" if done and left and over["left"] == ["a"] else f"{len(done)} {len(left)}"


def load(source: str) -> str:
    """100 files of a real load of which file 42 stops its worker twice, and one has another error."""
    from ops.proof import entity_load

    names = [f"P{n:04d}" for n in range(1, 101)]
    found = entity_load.load(source, names, killed={"P0042"}, broken={"P0007": "no answer from the storage"})
    if found.committed != set(names) - {"P0042", "P0007"}:
        return f"{len(found.committed)} loaded"
    reasons = "; ".join(f"{name}: {why}" for name, why in found.refused.items())
    failed = found.summary["failed"]
    return f"98 loaded, refused {reasons}, failed {failed}, ended with {found.code}"


def main() -> int:
    """All scenarios of LOAD-004."""
    cases = Cases()
    cases.same(
        "S-LOAD-004-1",
        "file 42 kills its worker",
        found=hundred,
        expected="99 loaded, failed: file 42, worker stopped by signal 11",
    )
    cases.same("S-LOAD-004-1", "the time ends", found=out_of_time, expected="some done, the others left")
    cases.same(
        "S-LOAD-004-1",
        "an error of the work itself",
        found=lambda: refused(fails),
        expected="{'b': 'no such column: x'}",
    )
    cases.same("S-LOAD-004-1", "no more processes than workers", found=few, expected=True)
    twice = "refused: worker stopped twice"
    cases.same(
        "S-LOAD-004-2",
        "second kill",
        found=lambda: refused(dies_at_b).replace("{'b': 'worker stopped twice (signal 9)'}", twice),
        expected="refused: worker stopped twice",
    )
    cases.same(
        "S-LOAD-004-2",
        "a worker that ends by itself",
        found=lambda: refused(leaves),
        expected="{'b': 'worker stopped twice (code 3)'}",
    )
    cases.same("S-LOAD-004-2", "killed only once", found=alone, expected="['a', 'b', 'c'], refused 0")
    for source in ("gus_dbw", "gus_bdl"):
        cases.same(
            "S-LOAD-004-2",
            f"the load of {source}",
            found=lambda source=source: load(source),
            expected="98 loaded, refused P0042: worker stopped twice (signal 11), failed 1, ended with 1",
        )
    cases.same("S-LOAD-004-3", "start method", found=fresh, expected='"spawn"')
    return cases.end()


def dies_at_b(item: str) -> str:
    """The worker of b is killed from outside, as the system does when the memory is full."""
    if item == "b":
        os.kill(os.getpid(), signal.SIGKILL)
    return item


if __name__ == "__main__":
    raise SystemExit(main())
