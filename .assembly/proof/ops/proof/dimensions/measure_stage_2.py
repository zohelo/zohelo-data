"""Scenario check of DIM-043: the working list of measures, dim_measure, is written to gold_stage and not to gold.

Written by the architect before the code. Only the config of warehouse/models/gold/poc_dim_measure.sql changes: its
alias stays dim_measure, and the schema is that of the folder gold_stage in warehouse/dbt_project.yml. The rows and
columns stay, and so does everything that reads the model by ref(). The comment of the model ends with the record of
requests that the architect took from the statistics of Cloudflare, in this line:

    Requests from outside to gold.dim_measure, 2026-11-27 to 2026-12-27: 0 (bi.zohelo.com/api/catalog, its only reader).

With 0 requests the change goes on; with one or more it stops and the architect is asked.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from hashlib import sha256
from typing import Any

import pyarrow as pa

from ops.proof.cases import Cases
from ops.proof.measures import put_lists
from ops.proof.observations import observation, put_observations
from ops.proof.product import tables
from ops.proof.store import ROOT, Store
from warehouse import kpi

MODEL = "warehouse/models/gold/poc_dim_measure.sql"
PROVES = ["warehouse/models/gold/poc_dim_measure.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
STAGE = "gold_stage.dim_measure"
BEFORE = {"measures": "52bfbb504f52ddde", "indicators": "01eef2752d4ce16b", "series": "d2dead2be9a03800"}
KPIS = {"jobs": "labour", "jobless_rate": "labour", "births": "population"}
LISTS = {
    "kpi": [
        {"kpi_key": "jobs", "name_en": "Jobs", "unit_key": "number"},
        {"kpi_key": "jobless_rate", "name_en": "Jobless", "unit_key": "percent"},
        {"kpi_key": "births", "name_en": "Births", "unit_key": "number"},
    ],
    "kpi_measure": [
        {"kpi_key": key, "source_system": source, "measure_key_pattern": pattern, "definition": "d", "priority": 1}
        for key, source, pattern in [
            ("jobs", "ilostat", "ilostat:work:jobs"),
            ("jobs", "eurostat", "eurostat:LFSA:%"),
            ("jobless_rate", "ilostat", "ilostat:work:rate"),
            ("births", "un_wpp", "un_wpp:%"),
        ]
    ],
    "unit_map": [
        {"source_system": "ilostat", "unit_code": "THS", "unit_key": "thousand"},
        {"source_system": "eurostat", "unit_code": "NR", "unit_key": "number"},
        {"source_system": "ilostat", "unit_code": "PC", "unit_key": "percent"},
    ],
    "indicator_subject": [{"source_system": "ilostat", "measure_key_pattern": "", "domain_key": "labour.employment"}],
    "measure_name": [{"measure_key": "ilostat:work:jobs", "name_pl": "Praca", "name_en": "Jobs"}],
}
SEEN = [
    observation("ilostat", block_id="work", measure="jobs", unit_code="THS", unit_name="thousand", value=17.5),
    observation("ilostat", block_id="work", measure="jobs", unit_code="THS", value=17.0, date_key=date(2024, 1, 1)),
    observation("ilostat", block_id="work", measure="rate", unit_code="PC", unit_name="percent", value=3.1),
    observation("eurostat", block_id="LFSA", measure="jobs", unit_code="NR", value=17400.0, frequency="Q"),
    observation("un_wpp", block_id="wpp", measure="births", unit_code="own", value=250.0),
    observation("nbp", block_id="gold", measure="price", value=512.4),
]  # fmt: skip
COVERAGE = [
    ("eurostat", "une_rt_m", "Unemployment", "loaded", 12),
    ("gus_dbw", "17_2_1_2024_pl", "Prices (2024)", "missing", 0),
    ("eurostat", "lfsa", "Labour force", "loaded", 5),
]


def digest(rows: Iterable[dict[str, Any]]) -> str:
    return sha256("\n".join(sorted(str(row) for row in rows)).encode()).hexdigest()[:16]


def differences(rows: list[dict[str, Any]], columns: str, before: str) -> str:
    """The rows against those of today, in the columns of today."""
    found = digest({name: row.get(name) for name in columns.split()} for row in rows)
    return "0 differences" if found == before else f"{len(rows)} other rows, {found}"


def series(store: Store) -> str:
    """The rows of all KPIs, as the program of the KPIs makes them from the tables of the store."""
    if store.exists("gold.dim_measure") or not store.exists(STAGE):
        return "gold.dim_measure is read"
    facts = [
        {"series_key": f"{row['measure_key']}|PL", "date_key": row["date_key"], **{
            name: row[name] for name in kpi.FACT_FIELDS if name not in ("series_key", "date_key")
        }}
        for row in SEEN
    ]  # fmt: skip
    slot = {f"slot_{number}_code": pa.array([None], pa.string()) for number in range(1, kpi.SLOTS + 1)}
    known = [{"series_key": row["series_key"], "breakdown_sk": 1, "is_total": True} for row in facts]
    area = {"geography_key": "PL", "name": "Polska", "level_name": "kraj", "country_key": "PL"}
    days = [date(2024, 1, 1), date(2025, 1, 1)]
    inputs = {
        "fact_all_annual": pa.Table.from_pylist(facts, kpi.FACT_SCHEMA),
        kpi.BRIDGE: pa.Table.from_pylist(store.rows("gold.bridge_kpi_measure")),
        kpi.INDICATOR: pa.Table.from_pylist(store.rows("gold.dim_indicator")),
        "dim_measure": pa.Table.from_pylist(store.rows(STAGE, "measure_key", "measure_name", "unit_key")),
        "dim_series": pa.Table.from_pylist(list({row["series_key"]: row for row in known}.values())),
        "dim_breakdown": pa.table({"breakdown_sk": [1], "dataset_key": ["none"], **slot}),
        "dim_breakdown_slot": pa.table({"dataset_key": ["none"], "slot": [1], "dimension_id": ["none"]}),
        "dim_geography": pa.Table.from_pylist([{**area, "wojewodztwo_key": "none"}]),
        "dim_calendar": pa.Table.from_pylist(
            [{"date_key": d, "year": d.year, "month_label": f"{d:%Y-%m}"} for d in days]
        ),
    }
    tables_of = kpi.rows(inputs, set(KPIS))
    empty = [name for name, table in tables_of.items() if not table.num_rows]
    if empty:
        return f"no rows of {', '.join(sorted(empty))}"
    rows = [row for name in sorted(tables_of) for row in tables_of[name].to_pylist()]
    return differences(rows, " ".join(kpi.COLUMNS), BEFORE["series"])


def main() -> int:
    cases = Cases()
    names = ("source", "block_id", "block_name", "status", "silver_rows")
    with Store() as store:
        put_lists(store, **LISTS)
        store.put("gold.coverage", [dict(zip(names, row, strict=True)) for row in COVERAGE])
        waiting = put_observations(store, SEEN)
        tables(store, "poc_dim_measure", "poc_dim_indicator", "bridge_kpi_measure", waiting_blocks=waiting)
        cases.same("S-DIM-043-2", "all KPIs", found=lambda: series(store), expected="0 differences")
    (ROOT / MODEL).read_text(encoding="utf-8")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
