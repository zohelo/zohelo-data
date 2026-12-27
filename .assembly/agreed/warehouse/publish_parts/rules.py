"""Makes and checks the content of the files; nothing here names a group of tables.

Moved here from warehouse/publish.py by PUBL-001.
Holds, unchanged: UNRESOLVED_LICENCE, licensed_sources, licence_gated, licence_blocked, remove, iso, put, get,
checked, schema_checked, LEVELS, FREQ_RANK, period_label, compare_latest, kpi_latest, parquet, SERIES_LEVELS,
kpi_series, DOMAIN_COLUMNS, kpi_entry, catalog_json, status_json, CALENDAR_LINES, ics_text, ics_time, calendar_ics,
seed.
"""

from pathlib import Path

SCHEMAS = Path(__file__).resolve().parents[1] / "published" / "schemas"
