"""Scenario check of FACTS-023: Gold holds facts, shared dimensions, dimensions of one source and bridges, nothing else.

Written by the architect before the change. The issues before this one removed, renamed or moved the old tables. Here:

ops/gold_shape.yaml
    grandfathered.untyped is `{}`. The comment above it says that nothing may be added again.
    conformed_dimensions also has breakdown, breakdown_member, breakdown_slot, concept, frequency, observation_status
    and series: they are shared by the facts of all sources, and their tables keep these names.
warehouse/models/gold/_gold.yml
    every shared dimension built in warehouse/models/gold says so since FACTS-040, the bridge that stands there too.
    Nothing changes here.
docs/gold-coverage.md
    the text is ready in .assembly/proof/docs/gold-coverage.md.patch.FACTS-023.

A table of Gold is a model or list that dbt writes to the group gold. A table is known by the name it has in the store;
the name of its file does not matter. The names: fact_<subject>[_<part>][_<frequency>] with a subject of
warehouse/seeds/subject_area.csv, dim_<shared name>, dim_<source>_<name>, bridge_<from>_<to>.
"""

from __future__ import annotations

from pathlib import Path
import tempfile

from ops.proof.cases import Cases
from ops.proof.removed import Project
from ops.proof.worlds.facts_four_kinds import Copy, Gold, exceptions, new_exception, new_table, page

PROVES = ["ops/gold_shape.yaml", "docs/gold-coverage.md"]


def main() -> int:
    """The five scenarios of FACTS-023."""
    cases, gold = Cases(), Gold(Project())
    cases.same("S-FACTS-023-1", "all tables", found=gold.others, expected="0 others")
    cases.same("S-FACTS-023-1", "the page about Gold names the four kinds", found=page, expected=True)
    cases.same("S-FACTS-023-2", "untyped", found=lambda: str(exceptions()), expected="{}")
    with tempfile.TemporaryDirectory() as folder:
        copy = Copy(Path(folder))
        cases.same("S-FACTS-023-3", "a new exception", found=lambda: new_exception(copy), expected="refused")
        cases.same("S-FACTS-023-3", "gold.my_table", found=lambda: new_table(copy), expected="refused")
    cases.same("S-FACTS-023-2", "tables with a line yesterday", found=gold.left, expected="0 left")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
