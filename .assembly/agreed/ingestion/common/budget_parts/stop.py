"""The kept count of a month and what it forbids; read from catalog_budget.yaml.

Moved here from ingestion/common/catalog_budget.py by OPER-023.
Holds, unchanged: config, cycle_start, ceiling, full_build, refusable, OVERRIDE_ENV, override, STATE_KEY,
WRITE_ATTEMPTS, FULL_BUILD_SELECTORS, MemoryStore, R2Store, fresh, current, _stamp, _update, check,
claim_full_build, block_retries, retry_blocked, record, _refused.
"""

from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parents[1] / "catalog_budget.yaml"
