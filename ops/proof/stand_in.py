"""Stands in for a file that another issue writes, so that a check needs no unfinished work.

    with stand_in("ops.access.terms_for", terms_for=lambda source, *_, **__: {"key": "a"}):
        found = credit("gus", "2026-12-23")

The names must be those of `.assembly/agreed/`. A file that exists already is used, with these names replaced.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import importlib
from pathlib import Path
import sys
from types import ModuleType
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def stand_in(module: str, **names: Any) -> Iterator[ModuleType]:
    """The module with these names, for as long as the block runs. What the block imports anew is forgotten after it."""
    package, _, last = module.rpartition(".")
    before = set(sys.modules)
    if (ROOT / f"{module.replace('.', '/')}.py").exists():
        found = importlib.import_module(module)
    else:
        found = ModuleType(module)
    changed = {name: value for name, value in names.items() if name != "__name__"}
    parts = {module: found}
    for parent in [package[:i] for i, sign in enumerate(package) if sign == "."] + [package] * bool(package):
        try:
            importlib.import_module(parent)
        except ModuleNotFoundError:
            folder = ModuleType(parent)
            folder.__path__ = [str(ROOT / parent.replace(".", "/"))]
            parts[parent] = folder
    held = dict(sys.modules)
    try:
        with mock.patch.dict(sys.modules, parts):
            holder = sys.modules.get(package)
            with (
                mock.patch.multiple(found, create=True, **changed) if changed else mock.patch.dict({}),
                mock.patch.object(holder, last, found, create=True) if holder else mock.patch.dict({}),
            ):
                try:
                    yield found
                finally:
                    held = dict(sys.modules)
    finally:
        for name in set(held) - before - set(parts):
            # patch.dict forgets everything new; a library such as duckdb cannot be loaded a second time, so it stays.
            if name.split(".")[0] not in {"ops", "warehouse", "ingestion"} or name.startswith("ops.proof"):
                sys.modules[name] = held[name]
                continue
            parent, _, short = name.rpartition(".")
            folder = sys.modules.get(parent)
            if folder is not None and getattr(folder, short, None) is held[name]:
                delattr(folder, short)  # "from <folder> import <file>" looks at the folder first
