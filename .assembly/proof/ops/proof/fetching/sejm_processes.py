"""Scenario check of FETCH-025: the steps of laws are fetched from the Sejm.

Written by the architect before the code. It runs the step landing.extract of sejm against a stand-in for the server
(ops/proof/sejm.py, ops/proof/laws.py) and a store of the check. What it relies on:

    the list         term<t>_processes, from /sejm/term<t>/processes?limit=5000 (without the limit the answer ends after
                     50). Term 9 has ended: its list is read once, that of term 10 in every run
    one process      term<t>_process_<number>, from /sejm/term<t>/processes/<number>, only for the entries whose
                     documentTypeEnum is BILL
    asked again      when changeDate of the list (time of Warsaw) is later than the version of the newest stored copy
                     (the time of its download, UTC); else never
    the act          act_<publisher>_<year>_<number>, from /eli/acts/<ELI>, for each such process with an ELI in the
                     list, once
    the order        term 10 before term 9, the highest print first (3001 before 471, 471-A behind 471); the act of a
                     process follows it at once
    one run          asks for at most 400 processes and prints "sejm: 400 of 1,000 processes stored". One listing of the
                     stored files tells what is there; a request for each would be 2,000 in every run
    one that fails   the run ends as failed, the others are stored; the next run asks for it and for none that is stored
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from typing import Any
from unittest import mock

from ops.proof.cases import Cases
from ops.proof.files import Files
from ops.proof.laws import act, brief, process
from ops.proof.persons import Settings
from ops.proof.publisher import Publisher, answer
from ops.proof.sejm import BASE, parliament

PROVES = ["ingestion/to_landing/sejm/__init__.py", "ingestion/to_landing/sejm/processes.py"]
RULES = {"sejm": {"persons_removed": ["birthDate"], "persons_files": ["term*_members"]}}
NEW = re.compile(r"(term\d+_process(es|_.+)|act_.+)")
LATER = "2099-01-01T00:00:00"


class Runs:
    """Runs of the step against one server and one store."""

    def __init__(self, files: Files, entries: list[dict[str, Any]]) -> None:
        self.files, self.pages = files, parliament()
        self.said, self.code, self.asked = "", "", list[str]()
        self.publish(entries)

    def publish(self, entries: list[dict[str, Any]]) -> None:
        """The server gives these processes and the acts they name."""
        for term in (9, 10):
            root = f"{BASE}/sejm/term{term}/processes"
            mine = [entry for entry in entries if entry["term"] == term]
            self.pages[f"{root}?limit=5000"] = [answer(200, json.dumps([brief(entry) for entry in mine]))]
            self.pages[root] = [answer(200, json.dumps([brief(entry) for entry in mine[:50]]))]
            for entry in mine:
                self.pages[f"{root}/{entry['number']}"] = [answer(200, json.dumps(entry, ensure_ascii=False))]
                if eli := entry.get("ELI"):
                    self.pages[f"{BASE}/eli/acts/{eli}"] = [answer(200, json.dumps(act(eli)))]

    def run(self) -> Runs:
        """The next run."""
        from ingestion.to_landing import sejm

        said = io.StringIO()
        with (
            Publisher(self.pages) as publisher,
            contextlib.redirect_stdout(said),
            mock.patch.object(sejm, "PAUSE_SECONDS", 0),
        ):
            try:
                self.code = str(sejm.ACTIVITIES["landing.extract"](None))
            except Exception as fault:
                self.code = str(fault)
        found = [url.removeprefix(BASE) for url in publisher.urls()]
        self.asked = [url for url in found if "/processes/" in url or "/eli/" in url]
        self.lists = [url for url in found if "/processes?" in url]
        self.said = said.getvalue()
        return self

    def stored(self) -> dict[str, bytes]:
        """The new files by name, each with a receipt; of several copies the newest."""
        receipts = [r for r in self.files.receipts("sejm") if NEW.fullmatch(r["entity"])]
        return {r["entity"]: self.files.read(r["object"]["key"]) for r in receipts}


@contextlib.contextmanager
def server(entries: list[dict[str, Any]]) -> Any:
    """The store and the server."""
    with Files() as files, Settings(RULES).around():
        yield Runs(files, entries)


LAW = process(10, 471, act="DU/2026/1248", rcl="RM-0610-43-24")


def one_law() -> str:
    """A law with its act, stored as sent."""
    with server([LAW, process(10, 470, kind=None), process(10, 472, kind="DRAFT_RESOLUTION")]) as runs:
        stored = runs.run().stored()
    wanted = {
        "term10_process_471": json.dumps(LAW, ensure_ascii=False).encode(),
        "act_DU_2026_1248": json.dumps(act("DU/2026/1248")).encode(),
    }
    single = {name: body for name, body in stored.items() if not name.endswith("_processes")}
    lists = sorted(name for name in stored if name.endswith("_processes"))
    if runs.code != "0" or single != wanted or lists != ["term10_processes", "term9_processes"]:
        return f"{sorted(stored)}, {runs.code} {runs.said[-300:]}"
    return f"{len(single)} files with receipt"


def order() -> str:
    """The order of the requests."""
    entries = [process(9, 3001), LAW, process(10, "471-A"), process(10, 3001), process(10, 99)]
    with server(entries) as runs:
        return " ".join(url.removeprefix("/sejm/").replace("/processes", "") for url in runs.run().asked)


def next_runs() -> tuple[str, str]:
    """A second run without news, and a third after one process changed."""
    with server([LAW, process(10, 500), process(9, 7)]) as runs:
        runs.run()
        quiet = f"{len(runs.run().asked)} asked, {len(runs.lists)} list"
        runs.publish([LAW, process(10, 500, act="DU/2026/1300", changed=LATER), process(9, 7)])
        changed = " ".join(runs.run().asked)
        newest = json.loads(runs.stored()["term10_process_500"]).get("ELI")
        return quiet, f"{changed}, stored with {newest}"


def long_load() -> tuple[str, str]:
    """1,000 processes: what the first run and the second did."""
    with server([process(10, number) for number in range(1, 1001)]) as runs:
        runs.run()
        said = re.search(r"sejm: (\d+ of [\d,]+) processes stored", runs.said)
        first = f'"{said.group(1)}"' if said and len(runs.asked) == 400 else f"{len(runs.asked)}: {runs.said[-300:]}"
        runs.run()
        return first, f"{len(runs.asked)} asked, from {runs.asked[0].rsplit('/', 1)[-1] if runs.asked else 'nothing'}"


def one_fails() -> str:
    """Process 2 of 3 is not there in the first run."""
    with server([process(10, number) for number in (1, 2, 3)]) as runs:
        address = f"{BASE}/sejm/term10/processes/2"
        good, runs.pages[address] = runs.pages[address], [answer(404)]
        first = "failed" if runs.run().code != "0" else "good"
        names = sorted(name[-1] for name in runs.stored() if "_process_" in name)
        runs.pages[address] = good
        return f"{first} with {'+'.join(names)}, then {' '.join(runs.run().asked)}"


def main() -> int:
    """All scenarios of FETCH-025."""
    cases = Cases()
    one, two, three = (f"S-FETCH-025-{n}" for n in (1, 2, 3))
    cases.same(one, "print 471 with its act", found=one_law, expected="2 files with receipt")
    cases.same(
        one,
        "the order",
        found=order,
        expected="term10/3001 term10/471 /eli/acts/DU/2026/1248 term10/471-A term10/99 term9/3001",
    )
    cases.same(
        one,
        "one that fails",
        found=one_fails,
        expected="failed with 1+3, then /sejm/term10/processes/2",
    )
    cases.same(two, "no news", found=lambda: next_runs()[0], expected="0 asked, 1 list")
    cases.same(
        two,
        "a process that became a law",
        found=lambda: next_runs()[1],
        expected="/sejm/term10/processes/500 /eli/acts/DU/2026/1300, stored with DU/2026/1300",
    )
    cases.same(three, "1,000 processes", found=lambda: long_load()[0], expected='"400 of 1,000"')
    cases.same(three, "the next run", found=lambda: long_load()[1], expected="400 asked, from 600")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
