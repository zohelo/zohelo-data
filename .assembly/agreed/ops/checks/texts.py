"""Rules about the shape of Gold and the texts of the models.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: GOLD_SHAPE, GOLD_MODELS, FREQUENCY_FACT, NOT_ENTITY, NOT_ENTITY_FOLDERS, BREAKDOWN_JSON,
BREAKDOWN_JSON_ALIAS, BREAKDOWN_JSON_TOKEN, SQL_COMMENT, ENTITY_SQL, SUBJECT_AREAS, FACT_MODEL, FACT_PARTS,
FACT_PART_REASONS, FACT_TYPES, breakdown_json_alias, breakdown_json_reader, breakdown_json_tables, fact_name,
subject_fact_problem, read_csv, fact_part_problems, BRIDGE, table_type, per_block_names, gold_shape_violations,
base_gold_shape, FACT_FREQUENCIES, fact_frequency_lists, gold_shape, CONFIG_LINE, model_headers, module_docstrings.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
