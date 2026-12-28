"""Scenario check of FETCH-006: a publisher that is down is put on hold.

Written by the architect before the code. It runs the step of the day with made-up records and an object store in the
memory. What it relies on:

    ingestion/to_landing/patterns/steps.yaml   sources.hold: {run: "<module of hold.py>:main", when: daily}
    ingestion/to_landing/patterns/hold.py      main(now="") -> int; now: "2026-12-27T09:00Z", else the clock
    publisher     the "provider" of the approved entries of the register; its sources are their "source_system"
    no answer     a failed record of a step landing.* with one of these reasons; any other end of such a step, good or
                  bad, is an answer:
                      https://data.example.org/a.csv answered 503, 4 tries          (any number from 500 to 599)
                      https://data.example.org/a.csv did not answer, 4 tries
                      503 Server Error: Service Unavailable for url: https://data.example.org/a.csv
                      HTTPSConnectionPool(host='data.example.org', port=443): Max retries exceeded with url: /a.csv
    on hold       in each of the last three spans of 7 days before `now` a source of the publisher got no answer, and
                  none got one
    the file      _control/state/holds/<publisher>.json in the bucket of the lakehouse; the name in lower case with "-"
                  for everything that is not a letter from a to z or a digit:
                      {"publisher": "Example Office", "state": "on hold", "reason": "publisher on hold",
                       "since": "2026-12-27", "sources": ["ex_a", ...], "url": <an address that did not answer>,
                       "tested": "", "late_since": {"ex_a": "2026-12-19", ...}}
                  late_since: the day of the last good data (last_good in _control/health.json, the newest of the
                  source) and longest_silence_days of the register
    the test      one request to that address on every 7th day after `since`, not tried again, whatever its end. Every
                  answer below 500 ends the hold: the file goes, the alert is closed and the step prints
                  "Example Office answers again, 4 sources planned"
    the alert     cause "hold:Example Office", raised when the hold begins and once more after 84 days, then for "the
                  owner" with the three choices in to_do (own download, a question to the publisher, parking)
    ops/runs/record.py (records), ops/runs/health.py (read) and ops/alerts/cause.py (raise_alert, close_alert) are
    stand-ins with the agreed names
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.worlds.fetching_hold import DAYS, SOURCES, URL, address, begins, down, held, record, step

PROVES = ["ingestion/to_landing/patterns/hold.py"]


def main() -> int:
    """All scenarios of FETCH-006."""
    cases = Cases()
    good = "_control/state/holds/<publisher>.json since 2026-12-27, 4 sources, 1 alert"
    cases.same("S-FETCH-006-1", "weeks 50, 51, 52 failed", found=begins, expected=good)
    pool = "HTTPSConnectionPool(host='data.example.org', port=443): Max retries exceeded with url: /a.csv"
    for reason in (
        f"{URL} did not answer, 4 tries",
        f"503 Server Error: Service Unavailable for url: {URL}",
        f"{pool} (Caused by NewConnectionError('refused'))",
    ):
        cases.same("S-FETCH-006-1", reason, found=lambda reason=reason: address(reason), expected=URL)
    for words, records, expected in (
        (
            "another source of the office in each week",
            [record(d, s) for d, s in zip(DAYS, SOURCES, strict=False)],
            "hold",
        ),
        ("weeks 51 and 52 only", down(*DAYS[1:]), "no hold"),
        ("three failures in one week", down("2026-12-22", "2026-12-23", "2026-12-24"), "no hold"),
        ("the page is gone in week 51", [*down(*DAYS), record(DAYS[1], "ex_a", f"{URL} answered 404")], "no hold"),
        ("only steps after the fetching fail", [{**r, "step": "bronze.load"} for r in down(*DAYS)], "no hold"),
    ):
        cases.same("S-FETCH-006-1", words, found=lambda records=records: held(records), expected=expected)
    where = "daily, ingestion.to_landing.patterns.hold:main, 0 inputs needed"
    cases.same("S-FETCH-006-1", "the step", found=step, expected=where)
    mixed = [*down(*DAYS), record(DAYS[2], "ex_a", "")]
    cases.same("S-FETCH-006-1", "source A good, source B failed", found=lambda: held(mixed), expected="no hold")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
