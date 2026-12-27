"""Starts the load of GUS BDL without its website and API, on the temporary object store of ops/proof/files.py.

    with Files() as files:
        held(files, groups(2423)[:400])
        run = start(files, groups(2423), new=["P0401"])
    run.code, run.printed, run.steps

`listed` is what the API lists, `new` the groups the website gives in this run. `run.steps` names the steps that were
started: "packages", "small", "refresh", "variables".
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
import io
import json
from types import SimpleNamespace
from typing import Any
from unittest import mock

from ops.proof.files import Files

MOMENT = "20261201T000000Z"


@dataclass
class Run:
    """How the load ended."""

    code: int = -1
    printed: str = ""
    steps: list[str] = field(default_factory=list)


def groups(number: int) -> list[str]:
    """The names of so many groups."""
    return [f"P{n:04d}" for n in range(1, number + 1)]


def held(files: Files, names: list[str]) -> None:
    """Receipts of groups that are stored; the files themselves are in the Archive as after every load."""
    for name in names:
        key = f"01_landing/gus_bdl/snapshot/data/{name}/{MOMENT}__{MOMENT}"
        receipt = {
            "subgroup_id": name,
            "entity": name,
            "version_token": MOMENT,
            "ingested_at": MOMENT,
            "part": {"index": 1, "total": 1},
            "sha256": "0" * 64,
            "size_bytes": 1,
            "object": {"key": f"{key}.zip"},
        }
        files.put(f"{key}.receipt.json", json.dumps(receipt).encode())


def _api(listed: list[str]) -> Any:
    subjects = [{"id": name, "name": name, "hasVariables": True} for name in listed]
    return SimpleNamespace(requests=0, deadline=None, subgroups=lambda: subjects, all_subjects=lambda: subjects)


@contextlib.contextmanager
def api(listed: list[str]) -> Any:
    """The API of GUS lists these groups."""
    from ingestion.to_landing.gus_bdl.api import Bdl

    def closed(*_: Any, **__: Any) -> Any:
        raise RuntimeError("a request to the API of GUS")

    with mock.patch.object(Bdl, "shared", lambda: _api(listed)), mock.patch.object(Bdl, "get_raw", closed):
        yield


def start(files: Files, listed: list[str], new: list[str], words: str = "initial", job: int = 0, jobs: int = 1) -> Run:
    """landing.extract with this filter."""
    from ingestion.to_landing import gus_bdl
    from ingestion.to_landing.gus_bdl import metadata, refresh, web_export, web_packages

    run, printed = Run(), io.StringIO()

    def step(name: str, stores: bool = False) -> Any:
        def main(*_: Any, **__: Any) -> int:
            run.steps.append(name)
            if stores:
                held(files, new)
            return 0

        return main

    options = SimpleNamespace(filter=words, budget_minutes=300, parallel_jobs=jobs, job_index=job)
    with (
        api(listed),
        mock.patch.object(web_packages, "main", step("packages")),
        mock.patch.object(web_export, "main", step("small", stores=True)),
        mock.patch.object(refresh, "main", step("refresh")),
        mock.patch.object(metadata, "main", step("variables")),
        contextlib.redirect_stdout(printed),
    ):
        run.code = gus_bdl.ACTIVITIES["landing.extract"](options)
    run.printed = printed.getvalue()
    return run
