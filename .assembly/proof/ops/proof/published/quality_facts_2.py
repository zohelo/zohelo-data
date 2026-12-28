"""Scenario check of PUBL-024: quality facts with every KPI.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/quality_facts.py:
copy that file as it stands and fill in its functions. What is settled here:

- content() of kpi_v3.py puts facts(rows of the source and dataset, state of the source) into every entry of "sources"
  as "quality"; kpi.schema.json asks for it. content() gets one more input, states=None: source to state, as states()
  gives it. A source without a state has {"checked": the day in taken, "publisher_date": "", "late": None}.
- newest is the period that begins last; of two that begin on the same day the shorter one. missing looks at years (A),
  half-years (S, "2026-S1"), quarters (Q) and months (M), each on its own; days are not looked at. Two series break in
  the same period: one entry. All lists go from old to new, those of missing in the order A, S, Q, M.
- states() reads the columns source, checked_at and published_version of the table coverage and the file late.json, a
  JSON list of {"source", "dataset", "state", ...}. checked is the newest checked_at. publisher_date is the newest
  published_version that begins with a date (20261223T080000Z or 2026-12-23). late is True when an entry of the source
  is "late", False when it has entries and none is late, None when it has none or there is no file. The group of the
  table comes from warehouse/build_parts/table_group.py, group("coverage").
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.published_quality_facts import in_run, known, no_file, unknown

PROVES = ["warehouse/publish_parts/quality_facts.py", "warehouse/publish_parts/kpi_v3.py"]


def main() -> int:
    """All cases."""
    cases = Cases()
    three = "S-PUBL-024-3"
    cases.same(
        three,
        "no date",
        found=lambda: unknown("publisher_date", ""),
        expected='null, "the publisher states no date", 1 reason',
    )
    cases.same(three, "no check", found=lambda: unknown("checked", ""), expected='null, "never checked", 1 reason')
    cases.same(three, "no state", found=lambda: unknown("late", None), expected='null, "no state yet", 1 reason')
    cases.same(three, "all known", found=known, expected=["2026-12-23", "2026-12-27", False, {}])
    try:
        in_run()
    except (Exception, SystemExit) as fault:
        {"eurostat": f"{type(fault).__name__}: {fault}"[:300]}
    cases.same(
        three,
        "no late.json",
        found=no_file,
        expected="{'checked': '2026-12-27', 'publisher_date': '', 'late': None}",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
