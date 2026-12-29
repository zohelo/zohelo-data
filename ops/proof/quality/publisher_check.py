"""Scenario check of QUAL-006: three values of a KPI, compared with those the publisher gives by another way.

Written by the architect before the code. The names that others use are agreed in
.assembly/agreed/warehouse/quality/publisher_check.py. warehouse/quality/publisher_check.yaml is the list WAYS below: a
KPI to the source and area of our series, the form of the answer and the address. All of them were tried on 2026-12-27.
What the coder also has to know about warehouse/quality/publisher_check.py:

    theirs(way: dict[str, str]) -> dict[str, float]
                period to value, read from the address with ingestion.to_landing.patterns.http.ask (from
                ingestion.to_landing.patterns import http, then http.ask(address)). Two forms:
                json-stat  "value" is an object from the number of the place to the value; the place of a period is
                           dimension.time.category.index[<period>]. The address chooses one member of every other
                           dimension. "2026-10" and "2024" are written as ours, a quarter is "2026-Q3" in both.
                bdl        results[0].values is a list of {"year": "2024", "val": 5.1}
    ours(kpi: str, source: str, area: str) -> dict[str, float]
                period to value of our series of the KPI without a breakdown (breakdown_json "{}"), also for a draft:
                warehouse.kpi.read(r2.catalog(), "gold", {kpi}) and warehouse.kpi.rows(<its "inputs">, {kpi})[kpi],
                with the period from warehouse.publish.period_label(date_key, frequency). When the series has several
                frequencies, only the rows of the frequency_default of the KPI (list kpi, warehouse/seed_rows.py). {}
                when read() answers no inputs.
    compare(kpi, ours, theirs, today) -> dict
                {"kpi", "date": today, "result", "text", "values"} for three periods of ours: the newest, the one before
                and the oldest. "values" is [{"period", "ours", "theirs"}], the oldest first; theirs is None where the
                publisher has no value. Both numbers are rounded to the largest number of decimals in all values of
                ours before they are compared. text: "equal, 3 of 3"; or "different: " and
                "2026-10, ours 5.1, theirs 5.2" for each difference, joined by "; ", with "theirs missing" for None.
                With fewer than three periods, what there is; without any, result "different", text "no values of ours".
    due(check: dict | None, today: str) -> bool
                Never compared, or older than 6 months: one of 2026-06-27 is due from 2026-12-28 on. "by hand" is never
                due again.
    main(today: str = "")
                Every KPI of the list kpi with the status "published" and every KPI of the .yaml that is due. One
                without a way gets {"kpi", "date", "result": "by hand", "text": "the publisher offers no second way",
                "values": []}. Each result goes to FOLDER/<kpi>.json with r2.storage_client(). A
                publisher that does not answer (http.PublisherError) leaves the old file and is named in a
                "::warning::". It
                prints "by hand, not compared: a, b" for all without a second way, also those of earlier runs, and
                "different, not to be published: c".
    good(check) True for "equal" and for "by hand". Nobody is asked to look: a KPI without a second way may be
                published, and the list names it.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.quality_publisher_check import OURS, compare, module

PROVES = ["warehouse/quality/publisher_check.py", "warehouse/quality/steps.yaml"]


def main() -> int:
    """All scenarios of QUAL-006."""
    cases = Cases()
    more = OURS | {"2024-01": 4.0, "2024-02": 4.1}

    cases.same(
        "S-QUAL-006-1",
        "the kept result: the newest, the one before and the oldest",
        found=lambda: compare(more, more),
        expected={
            "kpi": "unemployment_rate",
            "date": "2026-12-27",
            "result": "equal",
            "text": "equal, 3 of 3",
            "values": [
                {"period": "2024-01", "ours": 4.0, "theirs": 4.0},
                {"period": "2026-09", "ours": 5.1, "theirs": 5.1},
                {"period": "2026-10", "ours": 5.1, "theirs": 5.1},
            ],
        },
    )
    cases.same(
        "S-QUAL-006-2",
        "5.1 and 5.2",
        found=lambda: compare(OURS | {"2026-10": 5.2})["text"],
        expected="different: 2026-10, ours 5.1, theirs 5.2",
    )
    cases.same(
        "S-QUAL-006-2",
        "a period that the publisher does not have",
        found=lambda: [compare({"2026-08": 5.2, "2026-09": 5.1})[name] for name in ("result", "text")],
        expected=["different", "different: 2026-08, ours 5.0, theirs 5.2; 2026-10, ours 5.1, theirs missing"],
    )
    cases.same(
        "S-QUAL-006-2",
        "no values of ours",
        found=lambda: module().compare("a", {}, OURS, "2026-12-27")["text"],
        expected="no values of ours",
    )
    cases.same(
        "S-QUAL-006-2",
        "may the KPI be published",
        found=lambda: [
            module().good(check)
            for check in (
                {"result": "different"},
                {"result": "equal"},
                {"result": "by hand"},
                None,
            )
        ],
        expected=[False, True, True, False],
    )
    cases.same(
        "S-QUAL-006-3",
        "5.1 and 5.1000001",
        found=lambda: compare(OURS | {"2026-10": 5.1000001})["result"],
        expected="equal",
    )
    cases.same(
        "S-QUAL-006-3",
        "5.0 and 5.2: the decimals are those of the whole series",
        found=lambda: compare(OURS | {"2026-08": 5.2})["result"],
        expected="different",
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
