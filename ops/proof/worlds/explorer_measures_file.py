"""What the checks of EXPL-001 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
from typing import Any

from ops.proof.explorer_gold import gold, rules
from ops.proof.small_files import bucket
from ops.proof.tables import tables

FILE = "06_published/portal/v1/measures.json"
NOW = "2026-12-27T03:42:00Z"
MANY = 8000


def run(held: dict[str, Any], everyone: bool = False) -> tuple[int, str, bytes]:
    """The step: its answer, what it prints and the file."""
    out = io.StringIO()
    with bucket() as files, tables(held), rules(), contextlib.redirect_stdout(out):
        code = importlib.import_module("warehouse.explorer.measures_file").main(NOW, everyone)
    return code, out.getvalue(), files.get(FILE, b"")


def lines(everyone: bool = False) -> list[dict[str, Any]]:
    """The lines of the small Gold."""
    return list(json.loads(run(gold(), everyone)[2])["measures"])


def one(key: str) -> dict[str, Any]:
    """The line of this measure."""
    return next(line for line in lines() if line["id"] == key)
