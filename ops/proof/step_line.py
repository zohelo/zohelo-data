"""Reads one line of a steps.yaml, so that a proof can say how a program is started.

    from ops.proof.step_line import step_line

    step_line("warehouse/quality/steps.yaml", "quality.late")
    -> "warehouse.quality.late:main, when: daily"

The form of the file is agreed in .assembly/agreed/ops/steps.py. A name without a function behind it is an error.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def step_line(file: str, name: str) -> str:
    """What the line of this step says: its function, then after, when and at, where they are given."""
    lines = yaml.safe_load((ROOT / file).read_text(encoding="utf-8")) or {}
    if name not in lines:
        return f"{file} has no step {name}"
    line = lines[name] if isinstance(lines[name], dict) else {"run": lines[name]}
    module, _, function = str(line["run"]).partition(":")
    if not callable(getattr(importlib.import_module(module), function, None)):
        return f"{module} has no function {function}"
    return ", ".join([str(line["run"]), *(f"{word}: {line[word]}" for word in ("after", "when", "at") if word in line)])
