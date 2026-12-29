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

import json

from ops.proof.cases import Cases
from ops.proof.stand_in import stand_in
from ops.proof.worlds.storage_report import MONTH, NUMBERS, TODAY, cloud, gathered, made, records

PROVES = ["ops/cost/report.py", "ops/cost/steps.yaml", "ops/platform_inventory.py"]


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
    lambda: gathered(cloud(), "storage_gb", "requests", "by_cause", "minutes")
    causes = {"bronze.load": 1500, "silver_gold.build": 2000}
    if TODAY.day > 1:
        [
            (f"{MONTH}-01", 1000, {"bronze.load": 1000}),
            (TODAY.date().isoformat(), 2500, {**causes, "bronze.load": 500}),
        ]

    two = "S-STORE-002-2"
    lower = ["our count is 13 percent lower"]
    cases.same(two, "410,000 and 470,000", found=lambda: made("notes", requests_cloudflare=470_000), expected=lower)
    higher = ["our count is 17 percent higher"]
    cases.same(two, "410,000 and 350,000", found=lambda: made("notes", requests_cloudflare=350_000), expected=higher)
    cases.same(two, "10 percent", found=lambda: made("notes", requests=90, requests_cloudflare=100), expected=[])
    unknown = ["the count of Cloudflare is not known"]
    cases.same(two, "not known", found=lambda: made("notes", requests_cloudflare=None), expected=unknown)

    three = "S-STORE-002-3"
    cases.same(three, "1.00 on day 15", found=lambda: f"{made('forecast_usd'):.2f}", expected="2.00")
    cases.same(three, "on the last day", found=lambda: made("forecast_usd", day=30, cost_usd=1.23), expected=1.23)

    json.dumps({**NUMBERS, "forecast_usd": 1, "notes": [], "before": "No earlier month"}).encode()


def main() -> int:
    """Runs them with made-up records."""
    cases = Cases()
    with stand_in("ops.runs.record", records=records):
        scenarios(cases)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
