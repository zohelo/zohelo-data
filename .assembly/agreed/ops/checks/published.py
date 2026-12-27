"""Rules about the published files and the models of KPIs.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: PUBLISHED, PUBLISHED_SCHEMAS, JSON_TYPES, _schema_problems, dbt_compile, published_contract,
DOMAIN_SEED, DOMAIN_INTERNAL_COLUMNS, domain_columns_problems, PERIOD_FORMATS, published_v2_problems,
published_v2_seeds, METRICS_TABLE, KPI_FACT_ENTITIES, semantic_models, kpi_metrics.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
