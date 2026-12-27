"""Scenario check of KPI-013: a script decides what is published.

Written by the architect before the code. The names of warehouse/kpi_rules/status.py are agreed in
.assembly/agreed/warehouse/kpi_rules/status.py. What the coder also has to know:

    The eight conditions and the reason when one is not met:
      definitions   complete.missing() names definition_pl, definition_en or question: "definition_pl is missing",
      several
                    joined by " and "
      unit          it names unit or frequency: "unit is missing"
      subject       "subject is missing"
      series        "series is missing"
      range         no file warehouse/macros/value_range/*.sql has a row that begins with ['<kpi>', : "no possible
      range"
      terms         ops.access.terms_for.terms_for(<source>) is None for every source_system of the KPI in the list
                    kpi_measure: "no source with settled terms"
      comparison    warehouse.quality.publisher_check.good(kept(<kpi>)) is False: "differs from the publisher" when the
                    result is "different", "waits for the look of the owner" when it is "by hand", "not compared with
                    the
                    publisher" when there is none
      held back     the KPI stands in held_back.yaml: its reason there, word for word
    warehouse/kpi_rules/held_back.yaml is
        decides: false        the script only shows its list; the owner's yes turns it into true
        held_back: {}         <kpi>: <reason>
    main(today: str = "")     The daily step. before is FILE; while there is none, a KPI with the status "published"
    in the
                              list kpi counts as published. It prints "<n> KPIs would change" and one line for each,
                              "a: draft -> published" or "b: published -> draft: range"; with decides: true "<n> KPIs
                              changed" instead. Only with decides: true it writes FILE, with r2.storage_client() (from
                              ingestion.common import r2). The list kpi is never changed.
    A status that stays keeps its "since", a new one has today. The lists are read below root as in complete.py.

warehouse/kpi_rules/steps.yaml: kpi.status: {run: "warehouse.kpi_rules.status:main", when: daily}
"""

from __future__ import annotations

import contextlib
import importlib
import io
from pathlib import Path
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.lists import kpi, lists, series
from ops.proof.small_files import bucket
from ops.proof.stand_in import stand_in
from ops.proof.step_line import step_line

PROVES = ["warehouse/kpi_rules/status.py", "warehouse/kpi_rules/held_back.yaml", "warehouse/kpi_rules/steps.yaml"]
ROOT = Path(__file__).resolve().parents[3]
FILE = "_control/kpi_status.json"
HELD = "warehouse/kpi_rules/held_back.yaml"
KEYS = ("good", "no_range", "no_terms", "no_words", "differs", "by_hand", "new", "held")
LACKS = {"no_words": ["definition_pl", "frequency", "subject", "series", "question"]}
CHECKS = {"differs": {"result": "different"}, "by_hand": {"result": "by hand", "looked": ""}, "new": None}


@contextlib.contextmanager
def around(decides: bool = False, status: str = "draft") -> Any:
    """The program with eight KPIs, one for each reason, and the parts of the platform that it asks."""
    root = lists(
        {
            "kpi": [kpi(key, status=status) for key in KEYS],
            "kpi_measure": [series(key, "nbp:x" if key == "no_terms" else f"gus:{key}") for key in KEYS]
            + [series("good", "nbp:y", 2)],
        },
        {
            HELD: {"decides": decides, "held_back": {"held": "wait for the new base year"}},
            "warehouse/macros/value_range/gus.sql": "{% set bounds = [\n"
            + "\n".join(f"    ['{key}', '%', '0', '1e2']," for key in KEYS if key != "no_range")
            + "\n    ['no_range_at_all', '%', '0', '1'],\n] %}\n",
        },
    )

    def missing(key: str, _root: Any = None) -> list[str]:
        return LACKS.get(key, [])

    def good(check: dict[str, Any] | None) -> bool:
        return bool(check) and check["result"] == "equal"

    with (
        stand_in("warehouse.kpi_rules.complete", missing=missing, drafts=lambda _root=None: LACKS),
        stand_in("warehouse.quality.publisher_check", kept=lambda key: CHECKS.get(key, {"result": "equal"}), good=good),
        stand_in("ops.access.terms_for", terms_for=lambda source, *_, **__: {"key": "a"} if source == "gus" else None),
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


def run(decides: bool, files: dict[str, Any] | None = None, status: str = "draft") -> tuple[list[str], Any, set[str]]:
    """What the step prints, what it keeps and what may be published after it."""
    out = io.StringIO()
    with around(decides, status) as module, bucket(files) as held, contextlib.redirect_stdout(out):
        module.main("2026-12-27")
        return out.getvalue().strip().splitlines(), held.json(FILE) if FILE in held else None, module.published()


def main() -> int:
    """All scenarios of KPI-013."""
    cases = Cases()

    def all_met() -> str:
        with around() as module:
            found = module.conditions("good")
            met = f"{sum(not reason for reason in found.values())} of {len(found)} conditions"
            return f"{met}: {module.statuses({}, '2026-12-27')['good']['text']}"

    cases.same("S-KPI-013-1", "8 of 8 conditions", found=all_met, expected="8 of 8 conditions: published")

    def entry() -> Any:
        before = {"good": {"status": "published", "text": "published", "failed": [], "since": "2026-12-01"}}
        with around() as module:
            found = module.statuses(before, "2026-12-27")
        return found["good"], found["new"], list(found)

    cases.same(
        "S-KPI-013-1",
        "the entries",
        found=entry,
        expected=(
            {"status": "published", "text": "published", "failed": [], "since": "2026-12-01"},
            {"status": "draft", "text": "draft: comparison", "failed": ["comparison"], "since": "2026-12-27"},
            list(KEYS),
        ),
    )
    cases.same("S-KPI-013-2", "no range", found=lambda: told("no_range"), expected="draft: range")
    cases.same(
        "S-KPI-013-2",
        "several conditions, in their order",
        found=lambda: told("no_words"),
        expected="draft: definitions, unit, subject, series",
    )
    cases.same(
        "S-KPI-013-2",
        "the reasons",
        found=reasons,
        expected={
            "good": [],
            "no_range": ["no possible range"],
            "no_terms": ["no source with settled terms"],
            "no_words": [
                "definition_pl is missing and question is missing",
                "frequency is missing",
                "subject is missing",
                "series is missing",
            ],
            "differs": ["differs from the publisher"],
            "by_hand": ["waits for the look of the owner"],
            "new": ["not compared with the publisher"],
            "held": ["wait for the new base year"],
        },
    )
    cases.same("S-KPI-013-3", '"wait for the new base year"', found=lambda: told("held"), expected="draft: held back")

    def first_run() -> str:
        lines, kept, published = run(False)
        shown = "list shown" if lines == ["1 KPIs would change", "good: draft -> published"] else str(lines)
        return f"{shown}, {len(published) if kept is None else 'all'} switched"

    cases.same("S-KPI-013-4", "about 200 KPIs would change", found=first_run, expected="list shown, 0 switched")
    cases.same(
        "S-KPI-013-4",
        "until then the list kpi counts",
        found=lambda: run(False, {FILE: {}}, status="published")[2] == set(KEYS),
        expected=True,
    )

    def after_yes() -> Any:
        lines, kept, published = run(True)
        return lines, len(kept), kept["good"]["status"], published

    cases.same(
        "S-KPI-013-4",
        "after the yes of the owner",
        found=after_yes,
        expected=(["1 KPIs changed", "good: draft -> published"], 8, "published", {"good"}),
    )

    def settings() -> tuple[set[str], str]:
        with around():
            line = step_line("warehouse/kpi_rules/steps.yaml", "kpi.status")
        return set(yaml.safe_load((ROOT / HELD).read_text(encoding="utf-8"))), line

    cases.same(
        "S-KPI-013-4",
        "the settings of the first version",
        found=settings,
        expected=({"decides", "held_back"}, "warehouse.kpi_rules.status:main, when: daily"),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
