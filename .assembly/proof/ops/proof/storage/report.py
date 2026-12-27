"""Scenario check of STORE-002: the monthly report of storage and cost.

Written by the architect before the code. ops/cost/report.py holds the agreed names FILE, report, days and main, and

    numbers(month) -> dict    the numbers of a month ("2026-12") for report(), read from
        storage_gb           the sizes of all files in both storages (list_objects_v2), in GB of 1,000,000,000 bytes
        requests, by_cause   "requests" of the records of the month (ops.runs.record.records), together and by "step"
        minutes              start to end of these records, together, rounded to whole minutes
        requests_cloudflare  the sum of "count" of r2CatalogDataOperationsAdaptiveGroups for the days of the month,
                             asked
                             with POST at https://api.cloudflare.com/client/v4/graphql for PLATFORM_ACCOUNT_ID; None
                             when
                             the answer is not 200 or has "errors"
        cost_usd             storage above the 10 GB that are free, 0.015 USD for each GB, and 9 USD for every million
                             requests that was begun
    report(...)               USD are rounded to cents. "notes" gets "our count is 13 percent lower" (or "higher") when
        the two counts are more than 10 percent of Cloudflare's count apart, and "the count of Cloudflare is not known"
        when it is None
    days(count)               only days with a record, from the same records; "date" is the day of "start"
    main()                    the report of this month until today; the numbers of the month before come from its
                              file. It
        writes the answer of report() as JSON to FILE in the storage STORAGE_LAKEHOUSE_BUCKET_NAME and ends with 0

The free 10 GB and the price of a GB stand in ops/platform_inventory.py (FREE_GB, USD_PER_GB_MONTH): use them from
there.
ops/cost/steps.yaml starts main as cost.report daily, so that the file of the month is never older than a day.
"""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, timedelta
import importlib
import json
from typing import Any

from ops.proof.bucket import bucket
from ops.proof.cases import Cases
from ops.proof.parts import step, web
from ops.proof.stand_in import stand_in

PROVES = ["ops/cost/report.py", "ops/cost/steps.yaml", "ops/platform_inventory.py"]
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


def scenarios(cases: Cases) -> None:
    """All scenarios of STORE-002."""
    one = "S-STORE-002-1"
    gb = "140 GB, 10 free, 0.015 USD each => storage 1.95 USD"
    cases.same(one, gb, found=lambda: f"storage {made('storage_usd')} USD", expected="storage 1.95 USD")
    cases.same(one, "9 GB", found=lambda: made("storage_usd", storage_gb=9), expected=0)
    earlier = {**NUMBERS, "requests": 390_000}
    cases.same(one, "the month before", found=lambda: made("before", earlier)["requests"], expected=390_000)
    same = lambda: {name: value for name, value in made("all").items() if name in NUMBERS}  # noqa: E731
    cases.same(one, "all numbers", found=same, expected=NUMBERS)
    size = lambda: gathered(cloud(), "storage_gb", "requests", "by_cause", "minutes")  # noqa: E731
    causes = {"bronze.load": 1500, "silver_gold.build": 2000}
    cases.same(one, "gathered", found=size, expected=[12, 3500, causes, 71])
    cases.same(one, "the cost", found=lambda: gathered(cloud(), "cost_usd"), expected=[9.03])
    daily = "ops.cost.report:main, daily"
    cases.same(one, "the step", found=lambda: step("ops/cost/steps.yaml", "cost.report"), expected=daily)
    if TODAY.day > 1:
        two_days = [
            (f"{MONTH}-01", 1000, {"bronze.load": 1000}),
            (TODAY.date().isoformat(), 2500, {**causes, "bronze.load": 500}),
        ]
        cases.same(one, "the last days", found=last_days, expected=two_days)

    two = "S-STORE-002-2"
    lower = ["our count is 13 percent lower"]
    cases.same(two, "410,000 and 470,000", found=lambda: made("notes", requests_cloudflare=470_000), expected=lower)
    higher = ["our count is 17 percent higher"]
    cases.same(two, "410,000 and 350,000", found=lambda: made("notes", requests_cloudflare=350_000), expected=higher)
    cases.same(two, "10 percent", found=lambda: made("notes", requests=90, requests_cloudflare=100), expected=[])
    unknown = ["the count of Cloudflare is not known"]
    cases.same(two, "not known", found=lambda: made("notes", requests_cloudflare=None), expected=unknown)
    name = "requests_cloudflare"
    cases.same(two, "the count is read", found=lambda: gathered(cloud(), name), expected=[3600])
    cases.same(two, "it is refused", found=lambda: gathered(cloud(403), name), expected=[None])
    fault = [{"message": "not allowed"}]
    cases.same(two, "a fault", found=lambda: gathered(cloud(data=None, errors=fault), name), expected=[None])

    three = "S-STORE-002-3"
    cases.same(three, "1.00 on day 15", found=lambda: f"{made('forecast_usd'):.2f}", expected="2.00")
    cases.same(three, "on the last day", found=lambda: made("forecast_usd", day=30, cost_usd=1.23), expected=1.23)

    four = "S-STORE-002-4"
    cases.same(four, "no file before", found=lambda: made("before"), expected="No earlier month")
    first = (0, 3500, "No earlier month", "forecast right")
    cases.same(four, "the first file", found=lambda: kept(None), expected=first)
    file = json.dumps({**NUMBERS, "forecast_usd": 1, "notes": [], "before": "No earlier month"}).encode()
    cases.same(four, "a file before", found=lambda: kept(file), expected=(0, 3500, 410_000, "forecast right"))


def main() -> int:
    """Runs them with made-up records."""
    cases = Cases()
    with stand_in("ops.runs.record", records=records):
        scenarios(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
