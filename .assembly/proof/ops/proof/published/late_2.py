"""Scenario check of PUBL-020: publishing leaves the files of late tables as they are.

Written by the architect before the code, with the names of .assembly/agreed/warehouse/publish_parts/late.py: copy that
file as it stands and fill in its functions. What is settled here:

- The list of late tables is late_tables.read(). The tables of facts of a KPI follow from gold.bridge_kpi_measure (its
  measures) and gold.dim_indicator (their subject area and frequencies) with measure_keys, subject_areas and fact_names
  of warehouse/kpi.py.
- The own files of a KPI with a late table are not written: v1 kpi/<KPI>/series.parquet and latest.json, v2
  kpi/<KPI>/series.json. The same holds for catalog/<name>.parquet when its table is late, for geo/ when
  silver.prg_units is late, for topics.json when one of TOPIC_TABLES or silver.releases is late, and for v2
  calendar.json when silver.releases is late.
- Files with lines of many KPIs are written: catalog.json, latest.json and briefs.json. The lines of a late KPI are made
  from its published files: in v1 its entry of the published catalog.json is taken over, in v2 its published series.json
  takes the place of a new one, and the comparison with Gold leaves it out. A late KPI without published files is left
  out, like one that was never built.
- For each file that was left as it was the run prints one line "<name of the file>: " + said(table).
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.published_late import OF_B, V1, others, two_runs, with_b

PROVES = [
    "warehouse/publish_parts/late.py",
    "warehouse/publish_parts/files_v1.py",
    "warehouse/publish_parts/files_v2.py",
]


def main() -> int:
    """All cases."""
    cases = Cases()
    one = "S-PUBL-020-1"
    three = "S-PUBL-020-3"
    cases.same(one, "catalogue line", found=lambda: with_b("before")["entry"], expected="the same line")
    cases.same(
        one,
        "other late tables",
        found=lambda: two_runs(
            ["gold.kpi_measure", "gold.topic_matches", "silver.prg_units", "silver.releases"], others(V1)
        ),
        expected=[
            "v1/catalog/kpi_measure.parquet",
            "v1/geo/country.geojson",
            "v1/geo/gmina.geojson",
            "v1/geo/powiat.geojson",
            "v1/geo/voivodeship.geojson",
            "v1/review/topics.json",
        ],
    )
    cases.same(
        three,
        "report",
        found=lambda: [line for line in with_b("before")["lines"] if line.startswith(V1)],
        expected=[f"{name}: " + "unchanged: B is late" for name in OF_B if name.startswith(V1)],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
