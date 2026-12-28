"""Scenario check of KPI-024: a script decides what is published.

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

from ops.proof.cases import Cases
from ops.proof.worlds.kpis_status import INPUTS, around, told

PROVES = ["warehouse/kpi_rules/status.py", "warehouse/kpi_rules/steps.yaml"]


def main() -> int:
    """All scenarios of KPI-024."""
    cases = Cases()

    cases.same("S-KPI-024-3", '"wait for the new base year"', found=lambda: told("held"), expected="draft: held back")

    {"day": "2026-12-27", "changes": dict.fromkeys(("by_hand", "good"), "draft -> published")}

    cases.same(
        "S-KPI-024-6",
        "wages with settled terms, prices without",
        found=lambda: told("made"),
        expected="draft: terms",
    )

    def settled() -> str:
        with around(inputs={"wages": INPUTS["wages"]}) as module:
            return str(module.statuses({}, "2026-12-27")["made"]["text"])

    cases.same("S-KPI-024-6", "all inputs with settled terms", found=settled, expected="published")

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
