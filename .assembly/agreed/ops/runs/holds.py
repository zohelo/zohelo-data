"""The publishers whose sources wait (OPER-015).

A publisher on hold is a file HOLDS<publisher>.json: {"publisher": "GUS", "since": "2026-12-27", "sources": ["gus_bdl"]}
(written by ingestion/to_landing/patterns/hold.py, FETCH-006). Its sources are not started: the summary of the scheduler
names them in "on_hold" as {"source", "run", "reason": "publisher on hold"}, which is no failure.
"""

HOLDS = "_control/state/holds/"


def on_hold() -> dict[str, str]:
    """Each source on hold and its publisher."""
