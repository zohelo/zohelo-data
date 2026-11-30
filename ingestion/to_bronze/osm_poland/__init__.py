"""OpenStreetMap Poland (CD-027) Landing → Bronze activities.

bronze.load       load.py → bronze.osm_poland_tag_counts (one Parquet file per Landing file, one row per kind x key x value)
bronze.verify     ingestion/common/lineage.py --source osm_poland
landing.archive   ingestion/common/archive.py --source osm_poland (move to Archive)
archive.prune     ingestion/common/retention.py --source osm_poland (archive_policy.retention)
"""

from __future__ import annotations

SOURCE = "osm_poland"


def _load(p) -> int:
    from ingestion.to_bronze.osm_poland import load

    return load.load()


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
