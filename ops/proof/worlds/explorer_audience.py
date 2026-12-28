"""What the checks of EXPL-017 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
from datetime import date
import importlib
import io
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.explorer_gold import gold, rules
from ops.proof.small_files import bucket
from ops.proof.tables import tables

ROOT = Path(__file__).resolve().parents[3]
SETTING = "warehouse/explorer/audience.yaml"
YES = date(2027, 2, 1)


def ask(function: str, said: dict[str, Any] | None) -> Any:
    """What audience.py answers for a folder with this setting."""
    module = importlib.import_module("warehouse.explorer.audience")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / SETTING
        file.parent.mkdir(parents=True)
        if said is not None:
            file.write_text(yaml.safe_dump(said), encoding="utf-8")
        try:
            return getattr(module, function)(Path(folder))
        except ValueError:
            return "error"


def files(opened: bool) -> dict[str, bytes]:
    """All files that the explorer reads, made with this setting."""
    out = io.StringIO()
    with (
        bucket() as stored,
        tables(gold()),
        rules(),
        mock.patch("warehouse.explorer.audience.everyone", return_value=opened),
        contextlib.redirect_stdout(out),
    ):
        for name in ("measures_file", "blocks_file"):
            if importlib.import_module(f"warehouse.explorer.{name}").main():
                raise RuntimeError(out.getvalue())
        return {name: body for name, body in stored.items() if name.startswith("06_published/")}
