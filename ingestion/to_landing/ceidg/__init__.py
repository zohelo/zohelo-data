"""CEIDG Landing activities (code in extract.py).

landing.inspect   extract.py --mode inspect   the copies of the counts held, no requests
landing.extract   extract.py --mode load      read the 102 area x status counts (API v3) and land them, once a day
landing.verify    extract.py --mode verify    every receipt has its data file (Landing or Archive)
"""

from __future__ import annotations


def _extract(mode: str, p) -> int:
    from ingestion.to_landing.ceidg import extract

    return extract.main(["--mode", mode, "--budget-minutes", str(p.budget_minutes)])


ACTIVITIES = {
    "landing.inspect": lambda p: _extract("inspect", p),
    "landing.extract": lambda p: _extract("load", p),
    "landing.verify": lambda p: _extract("verify", p),
}
