"""Prison Service statistics: Landing → Bronze activities (register PLG-032).

bronze.load       newest copy of every landed monthly workbook → bronze.sw_statistics_cells (one row per non-empty
                  cell, ingestion/common/xlsx_cells.py through ingestion/common/gus_publications.py; partitioned by
                  entity = report month); a file that is no XLSX workbook → bronze.sw_statistics_rejected_files
bronze.verify     ingestion/common/lineage.py --source sw_statistics
landing.archive   ingestion/common/archive.py --source sw_statistics (move to Archive)
archive.prune     ingestion/common/retention.py --source sw_statistics (archive_policy.retention)

Empty cells are not rows and error cells keep their Excel text, so neither can become 0 in Silver.
"""

from __future__ import annotations

from ingestion.common import gus_publications


def _entities() -> list[str]:
    from ingestion.to_landing import sw_statistics as landing

    return sorted(landing.held())


ACTIVITIES = gus_publications.bronze_activities("sw_statistics", _entities)
