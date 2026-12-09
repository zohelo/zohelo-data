"""GDOŚ CRFOP: Landing → Bronze activities (register PL-ENV-017, #3662).

Landing is ingestion/to_landing/gdos_crfop/ (the newest workbook of each form of dane.gov.pl dataset 471).

bronze.load       load.py → bronze.gdos_crfop_rows (one Parquet file per Landing file); rejections →
                  bronze.gdos_crfop_rejected_files
bronze.verify     ingestion/common/lineage.py --source gdos_crfop
landing.archive   ingestion/common/archive.py --source gdos_crfop (move to Archive)
archive.prune     ingestion/common/retention.py --source gdos_crfop (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "gdos_crfop"


def _load(p) -> int:
    from ingestion.to_bronze.gdos_crfop import load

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
