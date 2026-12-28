"""Scenario check of KPI-025: a script decides what is published.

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

import yaml

from ops.proof.cases import Cases
from ops.proof.step_line import step_line
from ops.proof.worlds.kpis_status import FILE, FIRST, HELD, KEYS, ROOT, around, run

PROVES = ["warehouse/kpi_rules/status.py", "warehouse/kpi_rules/held_back.yaml", "warehouse/kpi_rules/steps.yaml"]


def main() -> int:
    """All scenarios of KPI-025."""
    cases = Cases()

    changes = ["by_hand: draft -> published", "good: draft -> published"]
    shown = {"day": "2026-12-27", "changes": dict.fromkeys(("by_hand", "good"), "draft -> published")}

    def first_run() -> str:
        lines, kept, published = run("2026-12-27")
        listed = lines[0] == "2 KPIs would change" and sorted(lines[1:3]) == changes
        return f"{'list shown' if listed else lines}, {'all' if FILE in kept else len(published)} switched"

    cases.same("S-KPI-025-4", "about 200 KPIs would change", found=first_run, expected="list shown, 0 switched")
    cases.same(
        "S-KPI-025-4",
        "the notice and the kept list",
        found=lambda: (run("2026-12-27")[0][3:], run("2026-12-27")[1]),
        expected=(
            ["::notice title=KPI status::2 KPIs will change with the first run after 2026-12-27"],
            {FIRST: shown},
        ),
    )
    cases.same(
        "S-KPI-025-4",
        "a second run on the same day",
        found=lambda: list(run("2026-12-27", {FIRST: shown})[1]),
        expected=[FIRST],
    )
    cases.same(
        "S-KPI-025-4",
        "until then the list kpi counts",
        found=lambda: run("2026-12-27", status="published")[2] == set(KEYS),
        expected=True,
    )

    def next_day() -> str:
        lines, kept, published = run("2026-12-28", {FIRST: shown})
        switched = len(published) if lines[0] == "2 KPIs changed" and sorted(lines[1:]) == changes else lines
        return f"{switched} switched, the one held back stays a {kept[FILE]['held']['status']}"

    cases.same(
        "S-KPI-025-5",
        "the list of 27 December, the run of 28 December",
        found=next_day,
        expected="2 switched, the one held back stays a draft",
    )
    cases.same(
        "S-KPI-025-5",
        "a published KPI that is held back",
        found=lambda: run("2026-12-28", {FIRST: shown}, status="published")[2],
        expected={"good", "by_hand"},
    )
    cases.same(
        "S-KPI-025-5",
        "every day after it",
        found=lambda: (run("2026-12-29", {FILE: {}})[0][0], len(run("2026-12-29", {FILE: {}})[1][FILE])),
        expected=("2 KPIs changed", len(KEYS)),
    )

    def settings() -> tuple[set[str], str]:
        with around():
            line = step_line("warehouse/kpi_rules/steps.yaml", "kpi.status")
        return set(yaml.safe_load((ROOT / HELD).read_text(encoding="utf-8"))), line

    cases.same(
        "S-KPI-025-4",
        "the settings of the first version",
        found=settings,
        expected=({"held_back"}, "warehouse.kpi_rules.status:main, when: daily"),
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
