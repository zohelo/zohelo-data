"""Parallel workers of which one may stop (LOAD-004)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import multiprocessing
import os
import queue
import time
from typing import Any

START_METHOD = "spawn"
_REFUSED_COUNT: dict[str, int] = {}


@dataclass
class Task:
    """A task for a worker, hashable by its entity ID."""

    eid: str
    data: dict[str, Any]

    def __hash__(self) -> int:
        return hash(self.eid)

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, Task) and self.eid == other.eid

    def __str__(self) -> str:
        return str(self.eid)


@dataclass
class ProcessContext:
    """Context for restarting a worker."""

    ctx: Any
    task_q: Any
    res_q: Any
    status_q: Any
    work: Callable[[Any], Any]


@dataclass
class RunState:
    """State of a run execution."""

    workers_list: list[Any]
    worker_tasks: dict[int, Any]
    active_jobs: dict[Any, bool]
    queue_items: list[Any]
    refused: dict[str, str]
    done: dict[Any, Any]


def _worker_loop(work: Callable[[Any], Any], task_q: Any, res_q: Any, status_q: Any) -> None:
    """Run work on items from task queue."""
    while True:
        item = task_q.get()
        if item is None:
            break
        status_q.put((os.getpid(), item))
        try:
            res = work(item)
            res_q.put((item, "ok", res))
        except (
            OSError,
            ValueError,
            RuntimeError,
            TypeError,
            KeyError,
            AttributeError,
            LookupError,
            ArithmeticError,
            AssertionError,
        ) as exc:
            res_q.put((item, "ok", {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}))
        finally:
            status_q.put((os.getpid(), None))


def _create_process_context(work: Callable[[Any], Any]) -> ProcessContext:
    """Create multiprocessing context and queues."""
    ctx = multiprocessing.get_context(START_METHOD)
    return ProcessContext(ctx, ctx.Queue(), ctx.Queue(), ctx.Queue(), work)


def _spawn_worker(pc: ProcessContext) -> Any:
    """Spawn a single worker process."""
    p = pc.ctx.Process(target=_worker_loop, args=(pc.work, pc.task_q, pc.res_q, pc.status_q))
    p.start()
    return p


def _drain_status(status_q: Any, worker_tasks: dict[int, Any]) -> None:
    """Drain status queue to track which task each worker is running."""
    while True:
        try:
            pid, item = status_q.get_nowait()
            if item is None:
                worker_tasks.pop(pid, None)
            else:
                worker_tasks[pid] = item
        except queue.Empty:
            break


def _fill_jobs(queue_items: list[Any], active_jobs: dict[Any, bool], task_q: Any, workers: int) -> None:
    """Start queued items up to worker limit."""
    while len(active_jobs) < workers and queue_items:
        item = queue_items.pop(0)
        task_q.put(item)
        active_jobs[item] = True


def _collect_results(res_q: Any, active_jobs: dict[Any, bool], done: dict[Any, Any], refused: dict[str, str]) -> None:
    """Collect completed results from result queue."""
    try:
        item, status, res = res_q.get(timeout=0.05)
        active_jobs.pop(item, None)
        if status == "ok":
            done[item] = res
        else:
            refused[item] = str(res)
    except queue.Empty:
        pass


def _refuse_or_retry(failed_item: Any, p: Any, state: RunState) -> None:
    """Refuse or retry a failed item whose worker died."""
    sig = -p.exitcode if p.exitcode < 0 else p.exitcode
    kind = "signal" if p.exitcode < 0 else "code"
    eid = str(_key(failed_item))
    _REFUSED_COUNT[eid] = _REFUSED_COUNT.get(eid, 0) + 1
    if _REFUSED_COUNT[eid] > 1:
        msg = f"worker stopped twice ({kind} {sig})"
        state.refused[failed_item] = msg
        print(f"{failed_item}: {msg}")
    else:
        msg = f"worker stopped by {kind} {sig}"
        print(f"{failed_item}: {msg}")
        state.queue_items.insert(0, failed_item)


def _handle_dead_worker(p: Any, pc: ProcessContext, state: RunState) -> None:
    """Handle a worker that stopped unexpectedly."""
    state.workers_list.remove(p)
    failed_item = state.worker_tasks.pop(p.pid, None)
    if failed_item is not None:
        state.active_jobs.pop(failed_item, None)
        _refuse_or_retry(failed_item, p, state)
    p2 = pc.ctx.Process(target=_worker_loop, args=(pc.work, pc.task_q, pc.res_q, pc.status_q))
    p2.start()
    state.workers_list.append(p2)


def _check_workers(pc: ProcessContext, state: RunState) -> None:
    """Check all workers and restart dead ones."""
    for p in list(state.workers_list):
        if not p.is_alive():
            _handle_dead_worker(p, pc, state)


def _run_iteration(pc: ProcessContext, state: RunState, workers: int) -> None:
    """Perform one iteration of status, queue filling, results collection, and worker check."""
    _drain_status(pc.status_q, state.worker_tasks)
    _fill_jobs(state.queue_items, state.active_jobs, pc.task_q, workers)
    _collect_results(pc.res_q, state.active_jobs, state.done, state.refused)
    _check_workers(pc, state)


def _key(item: Any) -> Any:
    """Return the entity ID if task, else the item."""
    if hasattr(item, "eid"):
        return item.eid
    return item


def run(work: Callable[[Any], Any], items: list[Any], workers: int, deadline: float | None = None) -> dict[str, Any]:
    """Runs work(item) for every item in new processes; work stands at the top level of its module."""
    _REFUSED_COUNT.clear()
    pc = _create_process_context(work)
    state = RunState(
        workers_list=[_spawn_worker(pc) for _ in range(workers)],
        worker_tasks={},
        active_jobs={},
        queue_items=list(items),
        refused={},
        done={},
    )
    while state.queue_items or state.active_jobs:
        if deadline is not None and time.monotonic() >= deadline:
            break
        _run_iteration(pc, state, workers)
        time.sleep(0.01)
    for p in state.workers_list:
        if p.is_alive():
            p.terminate()
            p.join()
    return {
        "done": {_key(k): v for k, v in state.done.items()},
        "refused": {_key(k): v for k, v in state.refused.items()},
        "left": [_key(t) for t in state.queue_items + list(state.active_jobs.keys())],
    }
