"""Centrum e-Zdrowia MZ-06 and MZ-11 statements: Landing → Bronze activities (register PLS-040).

Landing is ingestion/to_landing/cez_care_reports/ (one CSV or XLSX resource per table and report year of the
dane.gov.pl datasets "Zestawienia z realizacji opieki zdrowotnej nad uczniami ...", bulk_file pattern).

bronze.load       load.py → bronze.cez_care_reports_cells (one Parquet file per Landing file); rejections →
                  bronze.cez_care_reports_rejected_files
bronze.verify     ingestion/common/lineage.py --source cez_care_reports
landing.archive   ingestion/common/archive.py --source cez_care_reports (move to Archive)
archive.prune     ingestion/common/retention.py --source cez_care_reports (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "cez_care_reports"


def _load(p) -> int:
    from ingestion.to_bronze.cez_care_reports import load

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
