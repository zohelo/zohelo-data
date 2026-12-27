"""Scenario check of FACTS-030: old tables are removed, institutions.

Written by the architect before the change. The .sql files are removed by script. In the description files the entries
of the removed models go with their columns and tests; the entries of all other models stay as they are.

In _radon.yml the descriptions of radon_study_programme speak of radon_institution. They name the shared list of
organisations instead: the institution that leads a programme is a row of dim_organisation.

Not part of this issue: `gold:` and `size_guard` in ingestion/sources, the lists in ops/gold_shape.yaml (a name that no
program builds any more has no effect there), KPIs that share a name with an old table, comments in programs, and the
stored tables, which the weekly step for unused tables lists.
"""

from __future__ import annotations

from ops.proof.removed import Removal, prove

PROVES = [
    "warehouse/models/gold/_openalex.yml",
    "warehouse/models/gold/_radon.yml",
    "warehouse/models/gold/_rspo.yml",
    "warehouse/models/gold/institution_openalex.sql",
    "warehouse/models/gold/radon_institution.sql",
    "warehouse/models/gold/rspo_institution.sql",
]
REMOVAL = Removal(
    models=["institution_openalex", "radon_institution", "rspo_institution"],
    stays={"poc_build_openalex": 5, "radon_study_programme": 2, "poc_build_radon": 3, "poc_build_rspo": 3},
    new=["dim_organisation"],
)


def main() -> int:
    """The three scenarios of FACTS-030."""
    return prove(
        "FACTS-030",
        REMOVAL,
        matches="0 matches",
        clean="0 errors, 0 warnings on missing models",
        unchanged="0 differences",
    )


if __name__ == "__main__":
    raise SystemExit(main())
