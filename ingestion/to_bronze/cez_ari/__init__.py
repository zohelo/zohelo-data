"""Centrum e-Zdrowia acute respiratory infections report: Landing → Bronze activities (register PLS-039).

Landing is ingestion/to_landing/cez_ari/ (the newest CSV resource of dane.gov.pl dataset 3413, bulk_file
pattern).

bronze.load       load.py → bronze.cez_ari_rows (one Parquet file per Landing file); rejections →
                  bronze.cez_ari_rejected_files
bronze.verify     ingestion/common/lineage.py --source cez_ari
landing.archive   ingestion/common/archive.py --source cez_ari (move to Archive)
archive.prune     ingestion/common/retention.py --source cez_ari (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "cez_ari"


def _load(p) -> int:
    from ingestion.to_bronze.cez_ari import load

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
