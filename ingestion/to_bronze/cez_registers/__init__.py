"""Centrum e-Zdrowia registers: Landing → Bronze activities (registers PLS-041, PLS-042, PLS-043).

Landing is ingestion/to_landing/cez_registers/ (the daily exports of dane.gov.pl datasets 1925, 397 and 2134).

bronze.load       load.py → bronze.cez_registers_pharmacies, _products, _wholesalers (one Parquet file per Landing file,
                  allowlisted columns);
                  rejections → bronze.cez_registers_rejected_files
bronze.verify     ingestion/common/lineage.py --source cez_registers
landing.archive   ingestion/common/archive.py --source cez_registers (move to Archive)
archive.prune     ingestion/common/retention.py --source cez_registers (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "cez_registers"


def _load(p) -> int:
    from ingestion.to_bronze.cez_registers import load

    return load.load(p.budget_minutes)


def _verify(p) -> int:
    from ingestion.common import lineage

    return lineage.main(["--source", SOURCE])


def _archive(p) -> int:
    from ingestion.common import archive

    return archive.main(["--source", SOURCE])


def _prune(p) -> int:
    from ingestion.common import retention

    return retention.main(["--source", SOURCE])


ACTIVITIES = {"bronze.load": _load, "bronze.verify": _verify, "landing.archive": _archive, "archive.prune": _prune}
