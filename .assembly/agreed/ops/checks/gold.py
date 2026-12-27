"""Rules about the tables of Gold.

Moved here from ops/repo_check.py by DOCS-001.
Holds, unchanged: EXTERNAL, GOLD_ALIAS, GOLD_FOLDERS, gold_namespace, PER_BLOCK_TABLES, NOT_DBT_GOLD, gold_list,
observations_entries, GOLD_BLOCK_TAG, GOLD_SHARED_LISTS, GOLD_BLOCK_EXEMPT, SOURCE_MACROS, REGISTRATION,
REGISTERED_MODEL, REGISTERED_BLOCKS, CTE_NAME, MAP_GEOGRAPHY, registrations, VALUE_RANGES, VALUE_RANGE_CALL,
VALUE_RANGE_MODELS, MACRO_NAME, value_ranges, gold_blocks, GOLD_STAGING_NAME, GOLD_ONLY_READERS, gold_namespaces,
INCREMENTAL, POLICY_ROWS, EXCEPTION, full_rebuild, growth_allowance, git.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
