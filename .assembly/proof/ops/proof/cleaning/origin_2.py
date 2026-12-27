"""Scenario check of CLEAN-011: original files of nfz_contracts_providers and nfz_waiting_times_providers.

Written by the architect before the code. It fills the two clean tables that the models read in the temporary store
(ops/proof/newest_file.py) and builds both with their data tests. What it relies on:

    newest file     the one with the latest ingested_at among the rows that a row is made from
    raw_sha256      is never empty; the description files say so with a test not_null
"""

from __future__ import annotations

from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

import pyarrow as pa
import yaml

from ops.proof.cases import Cases
from ops.proof.models import once
from ops.proof.newest_file import Made, schema
from ops.proof.store import Store

PROVES = [
    "warehouse/models/silver/nfz_contracts/nfz_contracts_providers.sql",
    "warehouse/models/silver/nfz_waiting_times/nfz_waiting_times_providers.sql",
    "warehouse/models/silver/nfz_contracts/_nfz_contracts.yml",
    "warehouse/models/silver/nfz_waiting_times/_nfz_waiting_times.yml",
]
SILVER = Path(__file__).resolve().parents[3] / "warehouse/models/silver"
AGREEMENTS = schema("agreement_id contract_year branch_code provider_code", contract_year=pa.int32())
QUEUES = schema(
    "queue_id snapshot_month province_code provider_code resort_part_vii teryt_place", snapshot_month=pa.date32()
)
MONTH = date(2026, 6, 1)


def contracts(store: Store) -> Made:
    """Three agreements of one provider from two files, and two of another."""
    rows = [
        {"agreement_id": str(n), "contract_year": year, "branch_code": branch, "provider_code": code, "file": day}
        for n, (year, branch, code, day) in enumerate(
            [
                (2024, "07", "P1", "1 June"),
                (2025, "07", "P1", "1 May"),
                (2025, "07", "P1", "1 May"),
                (2026, "12", "P2", "1 July"),
                (2024, "12", "P2", "1 June"),
                (2026, "12", "P3", "1 April"),
            ]
        )
    ]
    names = [
        "branch_code",
        "provider_code",
        "first_contract_year",
        "last_contract_year",
        "contract_years",
        "agreements",
    ]
    today = [
        dict(zip(names, values, strict=True))
        for values in (("07", "P1", 2024, 2025, 2, 3), ("12", "P2", 2024, 2026, 2, 2), ("12", "P3", 2026, 2026, 1, 1))
    ]
    table = "silver.nfz_contracts_agreements"
    return Made(store, "nfz_contracts_providers", table, rows, AGREEMENTS, key="provider_code", today=today)


def queues(store: Store) -> Made:
    """The queues of two providers in one month, and one queue in each other province."""
    entries = [("07", "P1", "1", "1 June"), ("07", "P1", "1", "1 May"), ("07", "P1", "2", "1 May")]
    entries += [("07", "P2", "1", "1 July"), ("07", "P2", "1", "1 June")]
    others = [f"{n:02d}" for n in range(1, 17) if n != 7]  # a data test wants every province
    entries += [(code, f"Q{code}", "1", "1 April") for code in others]
    rows: list[dict[str, Any]] = [
        {
            "queue_id": str(n),
            "snapshot_month": MONTH,
            "province_code": province,
            "provider_code": code,
            "resort_part_vii": part,
            "teryt_place": "1465011",
            "file": day,
        }
        for n, (province, code, part, day) in enumerate(entries)
    ]
    names = ["province_code", "provider_code", "snapshot_month", "queue_entries", "places"]
    counts = [("07", "P1", 3, 2), ("07", "P2", 2, 1), *((code, f"Q{code}", 1, 1) for code in others)]
    today = [
        dict(zip(names, (province, code, "2026-06-01", entered, places), strict=True))
        for province, code, entered, places in counts
    ]
    table = "silver.nfz_waiting_times_queues"
    return Made(store, "nfz_waiting_times_providers", table, rows, QUEUES, key="provider_code", today=today)


def tested(file: str, model: str) -> str:
    """The tests of raw_sha256 in the description of the table."""
    described = yaml.safe_load((SILVER / file).read_text(encoding="utf-8"))["models"]
    (entry,) = (m for m in described if m["name"] == model)
    tests = [t for c in entry["columns"] if c["name"] == "raw_sha256" for t in c.get("tests") or c.get("data_tests")]
    return "not_null" if "not_null" in tests else f"tests {tests}"


def main() -> int:
    """All scenarios of CLEAN-011."""
    cases = Cases()
    with Store() as store:
        contract, queue = once(partial(contracts, store)), once(partial(queues, store))
        for words, made in (("nfz_contracts_providers", contract), ("nfz_waiting_times_providers", queue)):
            cases.same("S-CLEAN-011-1", words, found=lambda made=made: made().without(), expected="0 rows without it")
            cases.same(
                "S-CLEAN-011-2",
                f"1 May, 1 June in {words}",
                found=lambda made=made: made().file_of("P1"),
                expected="file of 1 June",
            )
            cases.same(
                "S-CLEAN-011-2",
                f"1 June, 1 July in {words}",
                found=lambda made=made: made().file_of("P2"),
                expected="file of 1 July",
            )
            cases.same(
                "S-CLEAN-011-3",
                f"all rows of {words}",
                found=lambda made=made: made().differences() if made().without()[0] == "0" else "no raw_sha256",
                expected="0 differences",
            )
    for file, model in (
        ("nfz_contracts/_nfz_contracts.yml", "nfz_contracts_providers"),
        ("nfz_waiting_times/_nfz_waiting_times.yml", "nfz_waiting_times_providers"),
    ):
        cases.same(
            "S-CLEAN-011-1", f"tests of {model}", found=lambda f=file, m=model: tested(f, m), expected="not_null"
        )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
