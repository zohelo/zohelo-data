"""Requests to the table catalogue by cause (OPER-011). The names stay importable from ingestion.common.catalog_budget.

MONTH holds, for one calendar month (UTC), how many requests each source and step sent, and the same per day:
    {"by_cause": {"eurostat": {"bronze.load": 721}}, "by_day": {"2026-12-15": {"eurostat": {"bronze.load": 721}}}}
`finish(source, activity)` adds to it after every step; two jobs at once lose no count. catalog_budget.yaml holds
"goal_per_month: 600000".

From OPER-042 on it also holds, by source and step, "receipts" (read one by one, all runs of the month together) and
"read_twice" (tables whose description one run asked for more than once, with the largest count of a run; {} for none):
    {"receipts": {"nbp": {"landing.verify": 300}}, "read_twice": {"nbp": {"bronze.verify": {"silver.x": 2}}}}
"""

MONTH = "_control/cost/requests/{month}.json"  # month: "2026-12"
