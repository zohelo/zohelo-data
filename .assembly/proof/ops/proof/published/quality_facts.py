"""Scenario check of PUBL-005: quality facts with every KPI.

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
from ops.proof.worlds.published_quality_facts import (
    breaks,
    every_frequency,
    facts,
    in_run,
    months,
    newest,
    one_break,
    said,
)

PROVES = ["warehouse/publish_parts/quality_facts.py", "warehouse/publish_parts/kpi_v3.py"]


def main() -> int:
    """All cases."""
    cases = Cases()
    one = "S-PUBL-005-1"
    two = "S-PUBL-005-2"
    cases.same(
        one,
        "2015-03 missing",
        found=lambda: said("missing", facts(months("2015-03"))),
        expected='"missing": ["2015-03"]',
    )
    cases.same(one, "nothing missing", found=lambda: facts(months())["missing"], expected=[])
    cases.same(
        one,
        "missing in one of two areas",
        found=lambda: facts([*months("2015-03"), *months(area="DE")])["missing"],
        expected=[],
    )
    cases.same(
        one,
        "years, half-years, quarters",
        found=every_frequency,
        expected=["2021", "2020-S2", "2021-S1", "2020-Q2", "2020-Q3", "2020-Q4"],
    )
    cases.same(one, "newest", found=lambda: newest("2025", "2026-Q3", "2026-08", "2026"), expected="2026-08")
    cases.same(one, "newest of one day", found=lambda: newest("2026", "2026-Q1", "2026-01"), expected="2026-01")
    cases.same(two, "2025 = 100 from 2026-01", found=one_break, expected='"breaks": [{"from":"2026-01"}]')
    cases.same(
        two,
        "two areas, and a marked break",
        found=breaks,
        expected='"breaks": [{"from":"2026-01"}] then [{"from": "2025-04"}]',
    )
    cases.same(two, "no break", found=lambda: facts(months())["breaks"], expected=[])
    try:
        in_run()
    except (Exception, SystemExit) as fault:
        {"eurostat": f"{type(fault).__name__}: {fault}"[:300]}
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
