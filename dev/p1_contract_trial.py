"""Gold P1 PR 6 trial (#3609), read-only: the tests that replace the metrics-table tests, run on production Gold,
and the KPI × measure pairs kpi_dimension reads (gold.concept_measures before, gold.bridge_kpi_measure after).
Deleted before the pull request."""

from __future__ import annotations

import json

from ingestion.common.r2 import catalog
from ingestion.common.report import annotate
from warehouse import build

TESTS = "kpi_value_range kpi_geography_unmatched kpi_measure_activated unit_map_pattern_ties bridge_kpi_measure"


def main() -> None:
    code, results, _tail = build._dbt(
        [
            "dbt",
            "test",
            "--target",
            "prod",
            "--project-dir",
            str(build.PROJECT),
            "--profiles-dir",
            str(build.PROJECT),
            "--select",
            *TESTS.split(),
        ]
    )
    tests = {r["unique_id"].split(".")[2]: {"status": r["status"], "failures": r.get("failures")} for r in results}
    annotate("notice", "p1 trial: tests", {"exit": code, "tests": tests})
    cat = catalog()
    old = cat.load_table(("gold", "concept_measures")).scan().to_arrow().to_pylist()
    new = cat.load_table(("gold", "bridge_kpi_measure")).scan().to_arrow().to_pylist()
    old_pairs = {(r["concept_key"], r["measure_key"], r["source_system"]) for r in old}
    new_pairs = {(r["kpi_key"], r["measure_key"], r["source_system"]) for r in new}
    annotate(
        "notice",
        "p1 trial: kpi_dimension pairs",
        {
            "concept_measures_rows": len(old),
            "concept_measures_pairs": len(old_pairs),
            "bridge_rows": len(new),
            "bridge_pairs": len(new_pairs),
            "only_old": sorted(map(list, old_pairs - new_pairs))[:30],
            "only_new": sorted(map(list, new_pairs - old_pairs))[:30],
            "duplicate_rows_old": len(old) - len(old_pairs),
        },
    )
    kd = cat.load_table(("gold", "kpi_dimension")).scan().to_arrow()
    annotate("notice", "p1 trial: kpi_dimension now", {"rows": kd.num_rows})
    print(json.dumps(tests))


if __name__ == "__main__":
    main()
