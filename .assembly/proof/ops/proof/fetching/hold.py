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

from collections.abc import Iterator
import contextlib
from datetime import date, timedelta
import importlib
import inspect
import io
from pathlib import Path
from typing import Any
from unittest import mock

import requests
import yaml

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

PROVES = ["ingestion/to_landing/patterns/steps.yaml", "ingestion/to_landing/patterns/hold.py"]
OFFICE = "Example Office"
FILE = "_control/state/holds/example-office.json"
URL = "https://data.example.org/a.csv"
SOURCES = ["ex_a", "ex_b", "ex_c", "ex_d"]
DAYS = ["2026-12-10", "2026-12-17", "2026-12-24"]  # weeks 50, 51 and 52
DOWN = f"{URL} answered 503, 4 tries"
CHOICES = ("own download", "question to the publisher", "parking")


def record(day: str, source: str, reason: str = DOWN, step: str = "landing.extract") -> dict[str, Any]:
    """The record of one run; without a reason it was good."""
    result = "failed" if reason else "good"
    names = {"start": f"{day}T05:00:00Z", "end": f"{day}T05:10:00Z", "result": result, "reason": reason}
    return {"run": "7", "source": source, "step": step, **names, "files": 0, "rows": 0, "requests": 4, "version": ""}


def entries() -> list[dict[str, Any]]:
    """The register: four sources of the office and one of another publisher."""
    common = {"status": "approved", "releases": "weekly", "longest_silence_days": 14}
    own = [{"id": f"X-{n}", "provider": OFFICE, "source_system": s, **common} for n, s in enumerate(SOURCES)]
    return [*own, {"id": "X-9", "provider": "Other Office", "source_system": "other", **common}]


class Days:
    """The step of the day, run as often as asked, and what it left behind."""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.records = records
        good = [{"source": s, "step": "landing.extract", "last_good": "2026-12-05T05:10Z"} for s in SOURCES]
        self.data = {"_control/health.json": {"sources": good}, "03_silver/ex_a/a.parquet": b"last good data"}
        self.store = Memory(dict(self.data))
        self.raised: list[dict[str, Any]] = []
        self.closed: list[str] = []
        self.asked: list[str] = []
        self.status = 503
        self.printed = ""

    def _send(self, _: requests.Session, request: requests.PreparedRequest, **__: Any) -> requests.Response:
        self.asked.append(str(request.url))
        if not self.status:
            raise requests.ConnectionError("no answer")
        answer = requests.Response()
        answer.status_code, answer.url, answer.request = self.status, str(request.url), request
        answer._content = b"a"
        return answer

    def _raise(self, cause: str, *more: Any, **names: Any) -> None:
        words = ("what", "since", "affected", "to_do", "who", "today")
        self.raised.append({"cause": cause, "who": "maintainer", **dict(zip(words, more, strict=False)), **names})

    @contextlib.contextmanager
    def _around(self) -> Iterator[None]:
        def since(day: str) -> list[dict[str, Any]]:
            return [r for r in self.records if r["start"][:10] >= day]

        health = self.data["_control/health.json"]
        with (
            self.store,
            stand_in("ops.runs.record", records=since),
            stand_in("ops.runs.health", read=lambda: health),
            stand_in(
                "ops.alerts.cause",
                raise_alert=self._raise,
                close_alert=lambda cause, *_, **__: self.closed.append(cause),
            ),
            stand_in("ingestion.common.register", entries=lambda *_, **__: entries()),
            mock.patch.object(requests.sessions.Session, "send", lambda session, *a, **b: self._send(session, *a, **b)),
        ):
            yield

    def run(self, day: str) -> Days:
        """The step on this day."""
        printed = io.StringIO()
        with self._around(), contextlib.redirect_stdout(printed):
            importlib.import_module("ingestion.to_landing.patterns.hold").main(f"{day}T09:00Z")
        self.printed = printed.getvalue()
        return self

    @property
    def file(self) -> Any:
        """The file of the hold."""
        return self.store.json(FILE)


def down(*days: str, source: str = "ex_b") -> list[dict[str, Any]]:
    """A source of the office got no answer on these days."""
    return [record(day, source) for day in days]


def begins() -> str:
    """Three weeks without an answer."""
    days = Days(down(*DAYS)).run("2026-12-27")
    hold = days.file
    good = hold["publisher"] == OFFICE and hold["url"] == URL and sorted(hold["sources"]) == SOURCES
    causes = [alert["cause"] for alert in days.raised]
    if not good or causes != [f"hold:{OFFICE}"]:
        return f"{hold}, {causes}"
    name = FILE.replace("example-office", "<publisher>")
    return f"{name} since {hold['since']}, {len(hold['sources'])} sources, {len(causes)} alert"


def address(reason: str) -> str:
    """The address that is kept for the tests when the runs failed for this reason."""
    return str(Days([record(day, "ex_b", reason) for day in DAYS]).run("2026-12-27").file["url"])


def next_day() -> str:
    """The day after, the hold is neither begun nor tested again."""
    days = Days(down(*DAYS)).run("2026-12-27").run("2026-12-28")
    return f"since {days.file['since']}, {len(days.raised)} alert, {len(days.asked)} requests"


def held(records: list[dict[str, Any]], day: str = "2026-12-27") -> str:
    """Is the office put on hold by these records?"""
    days = Days(records).run(day)
    return "hold" if days.store.keys("_control/state/holds/") or days.raised else "no hold"


def tested(day: str, status: int = 503) -> str:
    """What one day in the hold sends."""
    days = Days(down(*DAYS)).run("2026-12-27")
    days.status = status
    days.run(day)
    runs = [url for url in days.asked if "api.github.com" in url]
    there = "still on hold" if days.store.keys(FILE) else "hold file gone"
    if set(days.asked) - {URL}:
        return f"asked {days.asked}"
    return f"{len(days.asked)} request{'' if len(days.asked) == 1 else 's'}, {len(runs)} runs, {there}"


def every_week() -> int:
    """How many requests four weeks of daily steps send."""
    days, first = Days(down(*DAYS)), date(2026, 12, 27)
    for n in range(28):
        days.run((first + timedelta(days=n)).isoformat())
    return len(days.asked)


def ends(status: int = 200) -> str:
    """The test of 17 January is answered."""
    days = Days(down(*DAYS)).run("2026-12-27").run("2027-01-03").run("2027-01-10")
    days.status = status
    days.run("2027-01-17")
    gone = "hold file gone" if not days.store.keys(FILE) else "still on hold"
    said = days.printed.strip().rpartition("answers again, ")[2]
    return f"{gone}, {said}" + ("" if days.closed == [f"hold:{OFFICE}"] else f", closed {days.closed}")


def state() -> str:
    """What is known about a source on hold."""
    days = Days(down(*DAYS)).run("2026-12-27")
    left = {key: days.store.objects.get(key) for key in days.data if key.startswith("03_")}
    if left != {"03_silver/ex_a/a.parquet": b"last good data"}:
        return "its data is gone"
    return f'state "{days.file["state"]}", late since {days.file["late_since"]["ex_a"]}'


def week_12(last: str = "2027-03-21") -> str:
    """The alerts of twelve weeks."""
    days = Days(down(*DAYS)).run("2026-12-27")
    before = len(days.raised)
    day = date(2027, 3, 14)
    while day <= date.fromisoformat(last):
        days.run(day.isoformat())
        day += timedelta(days=1)
    alerts = days.raised[before:]
    if not alerts:
        return "no alert"
    texts = [sum(choice in alert["to_do"] for choice in CHOICES) for alert in alerts]
    if len(alerts) > 1 or alerts[0]["who"] != "the owner" or alerts[0]["cause"] != f"hold:{OFFICE}":
        return str(alerts)
    return f"alert text with {texts[0]} choices"


def step() -> str:
    """The line that has the step started."""
    folder = Path(__file__).resolve().parents[3] / "ingestion/to_landing/patterns"
    line = yaml.safe_load((folder / "steps.yaml").read_text(encoding="utf-8"))["sources.hold"]
    with Days([])._around():
        hold = importlib.import_module("ingestion.to_landing.patterns.hold")
        needed = [p for p in inspect.signature(hold.main).parameters.values() if p.default is p.empty]
    return f"{line['when']}, {line['run']}, {len(needed)} inputs needed"


def main() -> int:
    """All scenarios of FETCH-006."""
    cases = Cases()
    good = "_control/state/holds/<publisher>.json since 2026-12-27, 4 sources, 1 alert"
    cases.same("S-FETCH-006-1", "weeks 50, 51, 52 failed", found=begins, expected=good)
    cases.same("S-FETCH-006-1", "the day after", found=next_day, expected="since 2026-12-27, 1 alert, 0 requests")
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
    cases.same(
        "S-FETCH-006-2", "week 4", found=lambda: tested("2027-01-03"), expected="1 request, 0 runs, still on hold"
    )
    cases.same(
        "S-FETCH-006-2",
        "week 4, no connection",
        found=lambda: tested("2027-01-03", 0),
        expected="1 request, 0 runs, still on hold",
    )
    cases.same(
        "S-FETCH-006-2",
        "between the weeks",
        found=lambda: tested("2027-01-02"),
        expected="0 requests, 0 runs, still on hold",
    )
    cases.same("S-FETCH-006-2", "four weeks of days", found=every_week, expected=3)
    cases.same("S-FETCH-006-3", "200 on 2027-01-17", found=ends, expected="hold file gone, 4 sources planned")
    cases.same(
        "S-FETCH-006-3", "404 is an answer", found=lambda: ends(404), expected="hold file gone, 4 sources planned"
    )
    cases.same("S-FETCH-006-4", "last data 2026-12-05", found=state, expected='state "on hold", late since 2026-12-19')
    cases.same("S-FETCH-006-5", "week 12", found=week_12, expected="alert text with 3 choices")
    cases.same(
        "S-FETCH-006-5", "the days after", found=lambda: week_12("2027-04-04"), expected="alert text with 3 choices"
    )
    cases.same("S-FETCH-006-5", "week 11", found=lambda: week_12("2027-03-20"), expected="no alert")
    mixed = [*down(*DAYS), record(DAYS[2], "ex_a", "")]
    cases.same("S-FETCH-006-6", "source A good, source B failed", found=lambda: held(mixed), expected="no hold")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
