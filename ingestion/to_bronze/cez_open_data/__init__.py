"""Centrum e-Zdrowia open data: Landing → Bronze activities (registers PLS-036, PLS-037).

Landing is ingestion/to_landing/cez_open_data/ (the newest CSV resource of five series of dane.gov.pl
datasets 2592, 3010, 3021 and 3248, bulk_file pattern).

bronze.load       load.py → bronze.cez_open_data_rows (one Parquet file per Landing file); rejections →
                  bronze.cez_open_data_rejected_files
bronze.verify     ingestion/common/lineage.py --source cez_open_data
landing.archive   ingestion/common/archive.py --source cez_open_data (move to Archive)
archive.prune     ingestion/common/retention.py --source cez_open_data (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "cez_open_data"


def _load(p) -> int:
    from ingestion.to_bronze.cez_open_data import load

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
