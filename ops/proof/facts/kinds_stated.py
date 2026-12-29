"""Scenario check of FACTS-040: every shared dimension says its kind.

Written by the architect before the change. In warehouse/models/gold/_gold.yml each of the 14 models below gets the line
`config: {meta: {table_type: conformed_dimension}}`; nothing else in the file changes. The list of old exceptions in
ops/gold_shape.yaml stays until FACTS-023, so the rule about names says nothing yet. The check reads the project with
dbt (`dbt parse`, no store and no data).
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.removed import Project

PROVES = ["warehouse/models/gold/_gold.yml"]
SHARED = [
    "age",
    "breakdown",
    "breakdown_member",
    "breakdown_slot",
    "calendar",
    "concept",
    "frequency",
    "geography",
    "indicator",
    "observation_status",
    "series",
    "sex",
    "source",
    "unit",
]


def kinds(project: Project) -> dict[str, str]:
    """The kind that each shared dimension states."""
    names = {name: f"poc_dim_{name}" for name in SHARED}
    metas = {name: project.models.get(model, {}).get("config", {}).get("meta", {}) for name, model in names.items()}
    return {name: str(meta.get("table_type")) for name, meta in metas.items()}


def main() -> int:
    """The scenario of FACTS-040."""
    cases, project = Cases(), Project()

    def stated() -> str:
        found = kinds(project)
        silent = [name for name, kind in found.items() if kind != "conformed_dimension"]
        return f"{len(found) - len(silent)} of {len(found)}" + (f", not {' '.join(silent)}" if silent else "")

    cases.same("S-FACTS-040-1", "the shared dimensions", found=stated, expected="14 of 14")
    cases.same(
        "S-FACTS-040-1",
        "descriptions and tests stay",
        found=lambda: project.lost({"poc_dim_calendar": 1, "poc_dim_geography": 1, "bridge_kpi_measure": 1}),
        expected=[],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
