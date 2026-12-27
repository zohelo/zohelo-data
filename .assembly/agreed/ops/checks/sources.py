"""Rules about the register, the sources and what starts them.

Moved here from ops/repo_check.py by DOCS-001.
Holds, unchanged: SILVER_ALIAS, source_declarations, OPTIONAL_REF, OPTIONAL_PARENTS, GEOGRAPHY_CTES,
optional_parents, STATUSES, FAMILIES, REQUIRED, schedule_reasons, register, sql_code_cases, waiting_tests_cases,
SCHEDULER_WORKER, scheduler_worker.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
