"""Rules about the lists kept as CSV and the form of the SQL files.

Moved here from ops/repo_check.py by DOCS-002.
Holds, unchanged: SQLFLUFF, SQLFLUFF_ALL, changed_paths, macro_users, sqlfluff_targets, sqlfluff, tool, SEED_KEYS,
SEED_ROW_OWNER, SEED_ROWS_OPTIONAL, SEED_ROWS_SHARED, seed_file_problems, seed_rows_problems, SEED_ROW_READERS,
seed_files, seed_properties_problems.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
