"""Scenario check of FACTS-027: old tables are removed, Sejm, Senate and laws.

Written by the architect before the change. The .sql files are removed by script. In the description files the entries
of the removed models go with their columns and tests; the entries of all other models stay as they are.

Not part of this issue: `gold:` and `size_guard` in ingestion/sources, the lists in ops/gold_shape.yaml (a name that no
program builds any more has no effect there), KPIs that share a name with an old table, comments in programs, and the
stored tables, which the weekly step for unused tables lists.
"""

from __future__ import annotations

from ops.proof.removed import Removal, prove

PROVES = [
    "warehouse/models/gold/_sejm.yml",
    "warehouse/models/gold/_senat.yml",
    "warehouse/models/gold/_eli_pl.yml",
    "warehouse/models/gold/_kprm_work_list.yml",
    "warehouse/models/gold/parliament_sejm_votings.sql",
    "warehouse/models/gold/parliament_sejm_sitting_days.sql",
    "warehouse/models/gold/parliament_sejm_mps.sql",
    "warehouse/models/gold/parliament_sejm_prints.sql",
    "warehouse/models/gold/senate_votes.sql",
    "warehouse/models/gold/senate_sitting_days.sql",
    "warehouse/models/gold/legal_acts.sql",
    "warehouse/models/gold/government_drafts.sql",
]
REMOVAL = Removal(
    models=[
        "parliament_sejm_votings",
        "parliament_sejm_sitting_days",
        "parliament_sejm_mps",
        "parliament_sejm_prints",
        "senate_votes",
        "senate_sitting_days",
        "legal_acts",
        "government_drafts",
    ],
    stays={"poc_build_sejm": 8, "poc_build_senat": 8, "poc_build_eli_pl": 8, "poc_build_kprm_work_list": 8},
    new=[
        "fact_parliament_voting",
        "fact_parliament_voting_member",
        "fact_parliament_voting_sitting",
        "fact_legislation_act",
        "dim_person",
    ],
)


def main() -> int:
    """The three scenarios of FACTS-027."""
    return prove(
        "FACTS-027",
        REMOVAL,
        matches="0 matches",
        clean="0 errors, 0 warnings on missing models",
        unchanged="0 differences",
    )


if __name__ == "__main__":
    raise SystemExit(main())
