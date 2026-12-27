"""gold.publish, contract v2: the files of ``06_published/v2/`` that zohelo-bi reads (docs/published.md,
"Published layer contract v2").

``catalog.json``, ``latest.json``, ``kpi/<kpi_key>/series.json``, ``calendar.json``, ``briefs.json`` (release
briefs: the facts of each new KPI period) and ``status.json`` (the v1 file, copied), written by
``warehouse/publish.py`` after the v1 files when warehouse.yaml ``published_v2`` is true (``topics.json`` has
its own writer there). The v2 KPIs are the v2 keys of ``seeds/kpi_v2_map.csv`` with a concept in ``seeds/kpi.csv``
and Gold series from a ready, licensed source, whatever the concept's status (owner decision O37: v2 is the review
stage, no publishing decision; the status is shown in catalog.json); each ready source of the map is its own series
(O31). Sources whose licence is unresolved or missing never reach v2 (licence gate, O37). Geography keys come
from ``seeds/geography_v2.csv``, decimals from ``seeds/unit_decimals.csv``, curated members from
``seeds/kpi_member.csv``. Every JSON file is checked against ``published/schemas/v2/`` and the cross-file rules of
``ops.repo_check.published_v2_problems`` before it is written, and every number is read back against Gold.
"""

from warehouse.publish_parts.files_v2 import V2_PREFIX as V2_PREFIX
from warehouse.publish_parts.files_v2 import kpi_objects as kpi_objects
from warehouse.publish_parts.files_v2 import write as write
from warehouse.publish_parts.series_v2 import v2_kpis as v2_kpis
