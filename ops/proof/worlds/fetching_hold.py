"""What the checks of FETCH-006 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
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

from ops.proof.memory import Memory
from ops.proof.stand_in import stand_in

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
