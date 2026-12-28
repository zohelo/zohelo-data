"""What the checks of STORE-002 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, timedelta
import importlib
import json
from typing import Any

from ops.proof.bucket import bucket
from ops.proof.parts import web

GB = 1_000_000_000
TODAY = datetime.now(UTC).replace(tzinfo=None, hour=1, minute=0, second=0, microsecond=0)
MONTH = TODAY.strftime("%Y-%m")
BEFORE = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
NUMBERS = {
    "storage_gb": 140,
    "requests": 410_000,
    "requests_cloudflare": 412_000,
    "minutes": 900,
    "by_cause": {"silver_gold.build": 250_000, "bronze.load": 160_000},
    "cost_usd": 1.0,
}


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ops.cost.report")


def made(name: str, before: Any = None, day: int = 15, **changed: Any) -> Any:
    """One value of the report of a day of 30, with these numbers changed."""
    found = program().report("2026-11", {**NUMBERS, **changed}, before, day, 30)
    return found if name == "all" else found[name]


def record(when: str, step_name: str, requests: int, minutes: int = 10) -> dict[str, Any]:
    """A record of a run, by the agreed names."""
    begun = datetime.fromisoformat(when)
    end = begun + timedelta(minutes=minutes)
    times = {"start": f"{begun.isoformat()}Z", "end": f"{end.isoformat()}Z"}
    return {"run": "1", "source": "nbp", "step": step_name, **times, "requests": requests, "result": "good"}


RECORDS = [
    record(f"{BEFORE}-20T10:00:00", "bronze.load", 5),
    record(f"{MONTH}-01T00:00:00", "bronze.load", 1000, 20),
    record(TODAY.isoformat(), "silver_gold.build", 2000, 41),
    record((TODAY + timedelta(hours=1)).isoformat(), "bronze.load", 500),
]


def records(since: str) -> list[dict[str, Any]]:
    """The records from a day on, as ops/runs/record.py gives them."""
    return [row for row in RECORDS if row["start"] >= since]


def cloud(status: int = 200, **more: Any) -> Any:
    """The answer of Cloudflare: two groups of requests."""
    groups = [{"count": 2000, "dimensions": {}}, {"count": 1600, "dimensions": {}}]
    found = {"data": {"viewer": {"accounts": [{"r2CatalogDataOperationsAdaptiveGroups": groups}]}}, "errors": None}

    def answer(request: Any) -> tuple[int, Any]:
        asked = str(request.url) == "https://api.cloudflare.com/client/v4/graphql" and "proof" in str(request.body)
        return (status, {**found, **more}) if asked else (404, {})

    return answer


def gathered(answer: Any, *names: str) -> Any:
    """Numbers of this month from two storages of 8 and 4 GB and the records."""
    with bucket() as files, web(answer):
        files.put("landing", "05_archive/nbp/raw/a.bin", size=8 * GB)
        files.put("lake", "04_gold/x.parquet", size=4 * GB)
        found = program().numbers(MONTH)
    return [found[name] for name in names]


def kept(before: bytes | None) -> Any:
    """The file of this month after the step has run."""
    with bucket() as files, web(cloud()):
        if before:
            files.put("lake", f"_control/cost/{BEFORE}.json", before)
        ended = program().main()
        found = json.loads(files.body("lake", f"_control/cost/{MONTH}.json"))
    last = calendar.monthrange(TODAY.year, TODAY.month)[1]
    right = found["forecast_usd"] == round(found["cost_usd"] / TODAY.day * last, 2)
    earlier = found["before"] if isinstance(found["before"], str) else found["before"]["requests"]
    return ended, found["requests"], earlier, "forecast right" if right else found["forecast_usd"]


def last_days() -> Any:
    """The last days with a number."""
    found = program().days(2)
    return [(row["date"], row["requests"], row["by_cause"]) for row in found]
