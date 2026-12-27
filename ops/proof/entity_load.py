"""Starts the load of a large source (gus_dbw, gus_bdl, eurostat) without storage, tables or processes.

    result = load("gus_dbw", ["e1", "e2"], killed={"e2"})
    result.code, result.summary, result.committed, result.refused, result.printed

What the load would do for each file is answered here at once; ingestion/common/workers.py is a stand-in with the agreed
names. `killed`: files whose worker stops twice. `broken`: files at which the work itself fails, with the text. `most`:
after so many files the time is over. `big`: files of 1 TB; `result.alone` holds what a single worker loaded.
The load is the one of ingestion/to_bronze/<source>/entities.py, so its functions main, plan
and work, the committing of ingestion/common/entity_tables.py and the list of refused files are the real names.
"""

from __future__ import annotations

from collections.abc import Callable
import contextlib
from dataclasses import dataclass, field
import importlib
import io
import json
from typing import Any
from unittest import mock

from ops.proof.stand_in import stand_in

ENTITY = {"gus_dbw": "entity_id", "gus_bdl": "subgroup_id", "eurostat": "dataset_id"}
STOPPED = "worker stopped twice (signal 11)"


@dataclass
class Loaded:
    """How the load ended."""

    code: int = -1
    summary: dict[str, Any] = field(default_factory=dict)
    committed: set[str] = field(default_factory=set)
    refused: dict[str, str] = field(default_factory=dict)
    printed: str = ""
    alone: set[str] = field(default_factory=set)


def _plan(source: str, names: list[str], big: set[str]) -> dict[str, Any]:
    key = ENTITY[source]
    todo = [
        {
            key: name,
            "raw_sha256": f"{n:064x}",
            "recipe": f"{n:064x}",
            "tag": "tag",
            "size": 1 << 40 if name in big else n + 1,
            "data_key": f"01_landing/{source}/snapshot/data/{name}/x",
            "parts": [{"sha256": f"{n:064x}", "object": {"key": f"01_landing/{source}/snapshot/data/{name}/x"}}],
            "need_bronze": True,
            "bronze_uri": None,
            "redo": False,
        }
        for n, name in enumerate(names)
    ]
    counts = {"latest": len(todo), "subgroups": len(todo), "redo_rows": 0, "rejected": [], "remove": [], "no_data": []}
    return {"todo": todo, **counts}


def load(
    source: str,
    names: list[str],
    *,
    killed: set[str] | None = None,
    broken: dict[str, str] | None = None,
    most: int | None = None,
    big: set[str] | None = None,
) -> Loaded:
    """Runs main() of the load on files with these names."""
    result, key, begun = Loaded(), ENTITY[source], 0

    def work(item: dict[str, Any], *_: Any, **__: Any) -> dict[str, Any]:
        name = item[key]
        if name in (broken or {}):
            raise RuntimeError((broken or {})[name])
        parts = {part: f"s3://lake/{part}/{name}" for part in ("bronze", "silver", "dictionary")}
        more = {"rows": 1, "bronze_rows": 1, "dictionary_rows": 1, "bronze_action": "decoded"}
        return {key: name, "raw_sha256": item["raw_sha256"], "landing_key": "x", "status": "ok", **parts, **more}

    def run(one: Callable[[Any], Any], items: list[Any], workers: int, deadline: float | None = None) -> dict[str, Any]:
        nonlocal begun
        done, refused, left = {}, {}, []
        for item in items:
            if most is not None and begun >= most:
                left.append(item)
                continue
            begun += 1
            try:
                answer = one(item)
            except Exception as fault:
                refused[item] = str(fault)
                continue
            if answer[key] in (killed or set()):
                refused[item] = STOPPED
            else:
                done[item] = answer
                result.alone |= {answer[key]} if workers == 1 else set()
        return {"done": done, "refused": refused, "left": left}

    def replace(cat: Any, table: Any, column: str, files: dict[str, list[str]], *_: Any, **__: Any) -> dict[str, Any]:
        result.committed |= set(files)
        return {}

    def record(cat: Any, table: Any, rows: list[dict[str, Any]], *_: Any) -> None:
        result.refused.update({row["entity"]: row["error"] for row in rows})

    printed = io.StringIO()
    importlib.import_module("duckdb")  # a compiled library must stay after the stand-in, it can be loaded only once
    with stand_in("ingestion.common.workers", run=run, START_METHOD="spawn"):
        entities = importlib.import_module(f"ingestion.to_bronze.{source}.entities")
        if not hasattr(entities, "workers") and not hasattr(entities, "run"):
            raise RuntimeError("the load does not use ingestion/common/workers.py")
        patches = [
            mock.patch.object(entities, "catalog", lambda: None),
            mock.patch.object(entities, "s3", lambda: None),
            mock.patch.object(entities, "plan", lambda *_, **__: _plan(source, names, big or set())),
            mock.patch.object(entities, "work", work),
            mock.patch.object(entities.et, "configure", lambda *_, **__: None),
            mock.patch.object(entities.et, "replace", replace),
            mock.patch.object(entities.bf, "record_rejections", record),
        ]
        with contextlib.ExitStack() as stack, contextlib.redirect_stdout(printed):
            for patch in patches:
                stack.enter_context(patch)
            result.code = entities.main(["--minutes", "300"])
    result.printed = printed.getvalue()
    result.summary = json.loads(next(line for line in result.printed.splitlines() if line.startswith("{")))
    return result
