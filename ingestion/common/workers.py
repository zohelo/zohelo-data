"""Parallel workers of which one may stop (LOAD-004).

Every worker is a process of its own with its own connection, so the program knows which item a stopped worker had. That
item is tried once more alone, when the others are through.
"""

from __future__ import annotations

from collections.abc import Callable
from multiprocessing import get_context
from multiprocessing.connection import Connection, wait
from multiprocessing.context import SpawnProcess
import time
from typing import Any

START_METHOD = "spawn"

Work = Callable[[Any], Any]


def run(work: Work, items: list[Any], workers: int, deadline: float | None = None) -> dict[str, Any]:
    """Runs work(item) for every item in new processes; work stands at the top level of its module.

    {"done": {item: answer}, "refused": {item: reason}, "left": [items]}. An item whose worker stops is tried once
    more alone; stopped twice, it is refused with "worker stopped twice (signal 11)". An error of work itself refuses
    the item with the text of the error. deadline is a time of time.monotonic(); what was not begun by then is left."""
    found: dict[str, Any] = {"done": {}, "refused": {}, "left": []}
    for item in _all(work, items, workers, deadline, found):
        for again, kind in _all(work, [item], 1, deadline, found).items():
            found["refused"][again] = f"worker stopped twice ({kind})"
    return found


def _all(work: Work, items: list[Any], workers: int, deadline: float | None, found: dict[str, Any]) -> dict[Any, str]:
    """Adds the results to `found` and gives the items whose worker stopped, with how it stopped."""
    waiting, stopped = list(reversed(items)), dict[Any, str]()
    busy: dict[Connection, tuple[SpawnProcess, Any]] = {}
    free: list[tuple[Connection, SpawnProcess]] = []
    while True:
        while waiting and len(busy) < workers and (deadline is None or time.monotonic() < deadline):
            connection, process = free.pop() if free else _start(work)
            item = waiting.pop()
            busy[connection] = (process, item)
            connection.send(item)
        if not busy:
            break
        for ready in wait(list(busy)):
            process, item = busy.pop(ready)
            try:
                place, answer = ready.recv()
            except (EOFError, ConnectionResetError):
                stopped[item] = _how(item, process)
                continue
            found[place][item] = answer
            free.append((ready, process))
    for connection, process in free:
        connection.send(None)
        process.join()
    found["left"] += reversed(waiting)
    return stopped


def _start(work: Work) -> tuple[Connection, SpawnProcess]:
    """A new worker and the connection to it."""
    context = get_context(START_METHOD)
    here, there = context.Pipe()
    process = context.Process(target=_serve, args=(work, there), daemon=True)
    process.start()
    there.close()  # the worker holds the only other end, so its end shows here
    return here, process


class _Answer:
    """The result of one item. Any error of the work belongs to its item, and the worker goes on."""

    result: tuple[str, Any]

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, kind: type[BaseException] | None, fault: BaseException | None, trace: object) -> bool:
        if isinstance(fault, Exception):
            self.result = ("refused", str(fault))
        return isinstance(fault, Exception)


def _serve(work: Work, connection: Connection) -> None:
    """The worker: one item after the other, until none comes."""
    while (item := connection.recv()) is not None:
        with _Answer() as answer:
            answer.result = ("done", work(item))
        connection.send(answer.result)


def _how(item: Any, process: SpawnProcess) -> str:
    """How the worker ended, also printed: "signal 11" or "code 3"."""
    process.join()
    code = process.exitcode or 0
    kind = f"signal {-code}" if code < 0 else f"code {code}"
    print(f"{item}: worker stopped {'by' if code < 0 else 'with'} {kind}", flush=True)
    return kind
