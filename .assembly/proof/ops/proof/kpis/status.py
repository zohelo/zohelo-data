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

from typing import Any

from ops.proof.cases import Cases
from ops.proof.worlds.kpis_status import KEYS, around, reasons, told

PROVES = ["warehouse/kpi_rules/status.py", "warehouse/kpi_rules/steps.yaml"]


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

    {"day": "2026-12-27", "changes": dict.fromkeys(("by_hand", "good"), "draft -> published")}

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
