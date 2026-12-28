"""Scenario check of DIM-024: the working list of measures, dim_measure, is written to gold_stage and not to gold.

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

from ops.proof.cases import Cases
from ops.proof.measures import put_lists
from ops.proof.observations import observation, put_observations
from ops.proof.product import tables
from ops.proof.store import ROOT, Store

MODEL = "warehouse/models/gold/poc_dim_measure.sql"
PROVES = ["warehouse/models/gold/poc_dim_measure.sql"]
STORE = "ops.proof.store"  # the runner of the proofs starts it once for all
STAGE = "gold_stage.dim_measure"
# The columns and the digest of the rows below in the tables of today.
MEASURE = """measure_key dataset_key source_system block_id block_name measure_name measure_codes unit_key frequencies
    first_date last_date series points areas activated status silver_rows kpi_keys"""
INDICATOR = """indicator_sk measure_key source_system dataset_key block_id measure_name name_pl name_en kpi_keys
    unit_key
    conformed_unit_key base_unit_key source_sk unit_sk frequencies frequency first_date last_date additivity
    additivity_basis domain_key subject_area feed is_special is_inferred"""
BEFORE = {"measures": "52bfbb504f52ddde", "indicators": "01eef2752d4ce16b", "series": "d2dead2be9a03800"}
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


def main() -> int:
    cases = Cases()
    names = ("source", "block_id", "block_name", "status", "silver_rows")
    with Store() as store:
        put_lists(store, **LISTS)
        store.put("gold.coverage", [dict(zip(names, row, strict=True)) for row in COVERAGE])
        waiting = put_observations(store, SEEN)
        tables(store, "poc_dim_measure", "poc_dim_indicator", "bridge_kpi_measure", waiting_blocks=waiting)
        cases.same(
            "S-DIM-024-1",
            "dim_measure",
            found=lambda: (
                f"{STAGE}, {differences(store.rows(STAGE), MEASURE, BEFORE['measures'])}"
                if store.exists(STAGE)
                else "not in gold_stage"
            ),
            expected="gold_stage.dim_measure, 0 differences",
        )
        cases.same(
            "S-DIM-024-1",
            "nothing under the old name",
            found=lambda: store.exists("gold.dim_measure"),
            expected=False,
        )
        cases.same(
            "S-DIM-024-1",
            "dim_indicator",
            found=lambda: differences(store.rows("gold.dim_indicator"), INDICATOR, BEFORE["indicators"]),
            expected="0 differences",
        )
    (ROOT / MODEL).read_text(encoding="utf-8")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
