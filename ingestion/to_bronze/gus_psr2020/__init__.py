"""GUS PSR 2020 agricultural census: Landing → Bronze activities (register PLS-006).

Landing is the shared bulk_file pattern.

bronze.load       newest copy of every declared workbook → bronze.gus_psr2020_cells (one row per non-empty cell, the
                  shared workbook-cell shape): the .xlsx table workbooks with ingestion/common/xlsx_cells.py, the old
                  binary .xls of the "Raport z wyników" annex with xlrd (the decoder of mrpips_social_assistance, which
                  reads both, #2922); a file that is neither is rejected → bronze.gus_psr2020_rejected_files
bronze.verify     ingestion/common/lineage.py --source gus_psr2020
landing.archive   ingestion/common/archive.py --source gus_psr2020 (move to Archive)
archive.prune     ingestion/common/retention.py --source gus_psr2020 (archive_policy.retention)
"""

from __future__ import annotations

from ingestion.common import gus_publications

SOURCE = "gus_psr2020"


def bronze_load(entities: list[str], landing_root: str = "01_landing", namespace: str = "bronze") -> int:
    from ingestion.common import bulk_bronze
    from ingestion.to_bronze.mrpips_social_assistance import decode

    return bulk_bronze.load(
        SOURCE,
        (namespace, f"{SOURCE}_cells"),
        (namespace, f"{SOURCE}_rejected_files"),
        gus_publications.bronze_columns(),
        decode,
        "cells",
        landing_root=landing_root,
        lake_root="02_bronze" if namespace == "bronze" else namespace,
        specs=[{"entity": e} for e in sorted(entities)],
    )


def _entities() -> list[str]:
    from ingestion.to_landing.patterns import bulk_file

    return [spec["entity"] for spec in bulk_file.declaration(SOURCE)]


ACTIVITIES = {
    **gus_publications.bronze_activities(SOURCE, _entities),
    "bronze.load": lambda p: bronze_load(_entities()),
}
