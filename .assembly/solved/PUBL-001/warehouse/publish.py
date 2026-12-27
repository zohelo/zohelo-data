"""gold.publish: the sole writer of the published layer ``06_published/v1/`` (decision D5).

Reads Gold tables from the R2 Data Catalog and the KPI seeds in the repository and writes the
files described in docs/published.md (schemas in warehouse/published/schemas/): ``catalog/catalog.json``,
``catalog/<table>.parquet``, ``manifest.json``, ``kpi/<kpi_key>/latest.json`` / ``series.parquet``,
``feed/calendar.ics``, ``status.json`` and ``geo/country.geojson`` / ``geo/voivodeship.geojson``; and the topics
ranking (O32): ``06_published/v2/topics.json`` once warehouse.yaml ``topics.publish`` is true, until then only the
internal review copy ``06_published/v1/review/topics.json`` (data portal, after sign-in) and the run's job summary;
the internal table catalog ``06_published/v1/review/tables.json`` (warehouse/catalog.py ``build``: every dbt table with
its columns, tests and lineage, for the data portal's catalog panel and ops/tracker.py; not part of the contract);
and contract v2 for zohelo-bi under ``06_published/v2/`` (warehouse/publish_v2.py) when warehouse.yaml
``published_v2`` is true.

Licence gate (O37, docs/published.md): no row of a source whose licence is unresolved or missing (source.csv
``licence_key`` → licence.csv) reaches any published file, v1 or v2.
"""

from __future__ import annotations

from pathlib import Path

from warehouse.publish_parts.files_v1 import main as main
from warehouse.publish_parts.rules import get as get
from warehouse.publish_parts.rules import licensed_sources as licensed_sources
from warehouse.publish_parts.rules import period_label as period_label
from warehouse.publish_parts.rules import put as put
from warehouse.publish_parts.rules import remove as remove
from warehouse.publish_parts.rules import schema_checked as schema_checked
from warehouse.publish_parts.rules import seed as seed
from warehouse.publish_parts.tables_v1 import BUILD_WAIT_SECONDS as BUILD_WAIT_SECONDS
from warehouse.publish_parts.tables_v1 import gold as gold
from warehouse.publish_parts.tables_v1 import read_tables as read_tables

PROJECT = Path(__file__).resolve().parent
