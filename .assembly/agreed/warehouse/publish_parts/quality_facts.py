"""The facts on the quality of one source of a KPI (PUBL-005)."""

from typing import Any


def facts(rows: list[dict[str, Any]], state: dict[str, Any]) -> dict[str, Any]:
    """rows: the rows of one source and dataset of one KPI from warehouse/kpi.py.
    state: {"checked": "YYYY-MM-DD" or "", "publisher_date": "YYYY-MM-DD" or "", "late": True, False or None}.

    {"newest": "2026-11", "publisher_date": ..., "checked": ..., "late": ..., "missing": ["2015-03"],
     "breaks": [{"from": "2026-01"}], "why": {"publisher_date": "the publisher states no date"}}

    An unknown fact is None and has its reason in why: "the publisher states no date", "never checked", "no state yet".
    missing: periods between the first and the last that no area has, by frequency. breaks: a value with the status
    "break", or another unit_published than the period before in the same series."""


def states(sources: set[str]) -> dict[str, dict[str, Any]]:
    """Source to its state, from the table coverage (checked_at; published_version when it begins with a date) and
    _control/state/late.json of warehouse/quality/late.py."""
