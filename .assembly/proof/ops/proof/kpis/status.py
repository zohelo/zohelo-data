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
      terms         "no source with settled terms", when none of the source_systems of the KPI in the list kpi_measure
                    has them: ops.access.terms_for.terms_for(<source>) is None. The source "calculated" has the terms
                    of its inputs: ops.access.terms_for.strictest(<sources>), with the part before the first ":" of the
                    measures of every input in warehouse.kpi_rules.calculated.measures()[<kpi>]["inputs"]
      comparison    warehouse.quality.publisher_check.good(kept(<kpi>)) is False: "differs from the publisher" when the
                    result is "different", "not compared with the publisher" when there is none
      held back     the KPI stands in held_back.yaml: its reason there, word for word
    warehouse/kpi_rules/held_back.yaml is "held_back: {}", with <kpi>: <reason> for a KPI that stays a draft.
    main(today: str = "")     The daily step. before is FILE; while there is none, a KPI with the status "published"
    in the
                              list kpi counts as published. The list kpi is never changed. Nobody is asked:
        the first run         there is no FILE, and no FIRST or one of today. It switches nothing. It prints "<n> KPIs
                              would change", one line for each, "a: draft -> published" or "b: published -> draft:
                              range", and "::notice title=KPI status::<n> KPIs will change with the first run after
                              2026-12-27". It writes FIRST: {"day": today, "changes": {"a": "draft -> published"}}.
        every run after it    (FIRST of an earlier day, or FILE) prints "<n> KPIs changed" and the same lines, and
                              writes FILE. Files are read and written with r2.storage_client() (from ingestion.common
                              import r2).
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
            "by_hand": [],
            "new": ["not compared with the publisher"],
            "held": ["wait for the new base year"],
            "made": ["no source with settled terms"],
        },
    )
    cases.same("S-KPI-013-3", '"wait for the new base year"', found=lambda: told("held"), expected="draft: held back")

    changes = ["by_hand: draft -> published", "good: draft -> published"]
    shown = {"day": "2026-12-27", "changes": dict.fromkeys(("by_hand", "good"), "draft -> published")}

    def first_run() -> str:
        lines, kept, published = run("2026-12-27")
        listed = lines[0] == "2 KPIs would change" and sorted(lines[1:3]) == changes
        return f"{'list shown' if listed else lines}, {'all' if FILE in kept else len(published)} switched"

    cases.same("S-KPI-013-4", "about 200 KPIs would change", found=first_run, expected="list shown, 0 switched")
    cases.same(
        "S-KPI-013-4",
        "the notice and the kept list",
        found=lambda: (run("2026-12-27")[0][3:], run("2026-12-27")[1]),
        expected=(
            ["::notice title=KPI status::2 KPIs will change with the first run after 2026-12-27"],
            {FIRST: shown},
        ),
    )
    cases.same(
        "S-KPI-013-4",
        "a second run on the same day",
        found=lambda: list(run("2026-12-27", {FIRST: shown})[1]),
        expected=[FIRST],
    )
    cases.same(
        "S-KPI-013-4",
        "until then the list kpi counts",
        found=lambda: run("2026-12-27", status="published")[2] == set(KEYS),
        expected=True,
    )

    def next_day() -> str:
        lines, kept, published = run("2026-12-28", {FIRST: shown})
        switched = len(published) if lines[0] == "2 KPIs changed" and sorted(lines[1:]) == changes else lines
        return f"{switched} switched, the one held back stays a {kept[FILE]['held']['status']}"

    cases.same(
        "S-KPI-013-5",
        "the list of 27 December, the run of 28 December",
        found=next_day,
        expected="2 switched, the one held back stays a draft",
    )
    cases.same(
        "S-KPI-013-5",
        "a published KPI that is held back",
        found=lambda: run("2026-12-28", {FIRST: shown}, status="published")[2],
        expected={"good", "by_hand"},
    )
    cases.same(
        "S-KPI-013-5",
        "every day after it",
        found=lambda: (run("2026-12-29", {FILE: {}})[0][0], len(run("2026-12-29", {FILE: {}})[1][FILE])),
        expected=("2 KPIs changed", len(KEYS)),
    )
    cases.same(
        "S-KPI-013-6",
        "wages with settled terms, prices without",
        found=lambda: told("made"),
        expected="draft: terms",
    )

    def settled() -> str:
        with around(inputs={"wages": INPUTS["wages"]}) as module:
            return str(module.statuses({}, "2026-12-27")["made"]["text"])

    cases.same("S-KPI-013-6", "all inputs with settled terms", found=settled, expected="published")

    def settings() -> tuple[set[str], str]:
        with around():
            line = step_line("warehouse/kpi_rules/steps.yaml", "kpi.status")
        return set(yaml.safe_load((ROOT / HELD).read_text(encoding="utf-8"))), line

    cases.same(
        "S-KPI-013-4",
        "the settings of the first version",
        found=settings,
        expected=({"held_back"}, "warehouse.kpi_rules.status:main, when: daily"),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
