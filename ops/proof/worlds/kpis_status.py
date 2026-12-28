"""What the checks of KPI-013 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any
from unittest import mock

from ops.proof.lists import kpi, lists, series
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in

ROOT = Path(__file__).resolve().parents[3]
FILE, FIRST = "_control/kpi_status.json", "_control/kpi_status_first.json"
HELD = "warehouse/kpi_rules/held_back.yaml"
KEYS = ("good", "no_range", "no_terms", "no_words", "differs", "by_hand", "new", "held", "made")
LACKS = {"no_words": ["definition_pl", "frequency", "subject", "series", "question"]}
INPUTS = {"wages": {"measures": ["gus:1"]}, "prices": {"measures": ["nbp:1", "nbp:2"]}}
CHECKS = {"differs": {"result": "different"}, "by_hand": {"result": "by hand"}, "new": None}


@contextlib.contextmanager
def around(status: str = "draft", inputs: Any = None) -> Any:
    """The program with nine KPIs, one for each reason, and the parts of the platform that it asks."""
    root = lists(
        {
            "kpi": [kpi(key, status=status) for key in KEYS],
            "kpi_measure": [
                series(key, {"no_terms": "nbp:x", "made": "calculated:made"}.get(key, f"gus:{key}")) for key in KEYS
            ]
            + [series("good", "nbp:y", 2)],
        },
        {
            HELD: {"held_back": {"held": "wait for the new base year"}},
            "warehouse/macros/value_range/gus.sql": "{% set bounds = [\n"
            + "\n".join(f"    ['{key}', '%', '0', '1e2']," for key in KEYS if key != "no_range")
            + "\n    ['no_range_at_all', '%', '0', '1'],\n] %}\n",
        },
    )

    def missing(key: str, _root: Any = None) -> list[str]:
        return LACKS.get(key, [])

    def good(check: dict[str, Any] | None) -> bool:
        return bool(check) and check["result"] in {"equal", "by hand"}

    def terms(source: str, *_: Any, **__: Any) -> dict[str, str] | None:
        return {"key": "a"} if source == "gus" else None

    def strictest(sources: Any, *_: Any, **__: Any) -> dict[str, str] | None:
        return {"key": "a"} if set(sources) == {"gus"} else None

    with (
        stand_in("warehouse.kpi_rules.complete", missing=missing, drafts=lambda _root=None: LACKS),
        stand_in("warehouse.quality.publisher_check", kept=lambda key: CHECKS.get(key, {"result": "equal"}), good=good),
        stand_in("ops.access.terms_for", terms_for=terms, strictest=strictest),
        stand_in("warehouse.kpi_rules.calculated", measures=lambda _root=None: {"made": {"inputs": inputs or INPUTS}}),
    ):
        module = importlib.import_module("warehouse.kpi_rules.status")
        with mock.patch.object(module, "ROOT", root):
            yield module


def told(key: str) -> str:
    """The status of a KPI in the words of the issue."""
    with around() as module:
        return str(module.statuses({}, "2026-12-27")[key]["text"])


def reasons() -> dict[str, list[str]]:
    """The reasons of every KPI."""
    with around() as module:
        return {key: [reason for reason in module.conditions(key).values() if reason] for key in KEYS}


def run(day: str, files: dict[str, Any] | None = None, status: str = "draft") -> tuple[list[str], Any, set[str]]:
    """What the step prints on this day, what it keeps (FILE and FIRST) and what may be published after it."""
    out = io.StringIO()
    with around(status) as module, bucket(files) as held, contextlib.redirect_stdout(out):
        module.main(day)
        kept = {name: held.json(name) for name in (FILE, FIRST) if name in held}
        return out.getvalue().strip().splitlines(), kept, module.published()
