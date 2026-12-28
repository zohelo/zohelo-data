"""What the checks of FETCH-020 and its other parts build: the given data and how a result is read.

Written by the architect before the code; it holds no case itself.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from typing import Any
from unittest import mock

from ops.proof.files import Files
from ops.proof.persons import Settings
from ops.proof.publisher import Publisher, answer
from ops.proof.sejm import BASE, parliament, voting
from ops.proof.store import BUCKETS

STATE = "_control/state/parts_sejm.json"
RULES = {"sejm": {"persons_removed": ["birthDate"], "persons_files": ["term*_members"]}}
ONE = re.compile(r"/term(\d+)/votings/(\d+)/(\d+)$")


class Runs:
    """Runs of the step against one server and one store."""

    def __init__(self, files: Files, pages: dict[str, Any]) -> None:
        self.files, self.pages = files, pages
        self.asked: list[tuple[int, ...]] = []
        self.said, self.code, self.lists = "", "", 0

    def run(self) -> Runs:
        """The next run."""
        from botocore.client import BaseClient

        from ingestion.to_landing import sejm

        said, counted, call = io.StringIO(), [], BaseClient._make_api_call

        def counting(client: Any, name: str, given: dict[str, Any]) -> Any:
            counted.append(name)
            return call(client, name, given)

        with (
            Publisher(self.pages) as publisher,
            contextlib.redirect_stdout(said),
            mock.patch.object(BaseClient, "_make_api_call", counting),
        ):
            try:
                self.code = str(sejm.ACTIVITIES["landing.extract"](None))
            except Exception as fault:
                self.code = str(fault)
        found = (ONE.search(url) for url in publisher.urls())
        self.asked = [tuple(int(part) for part in match.groups()) for match in found if match]
        self.said, self.lists = said.getvalue(), counted.count("ListObjectsV2")
        return self

    def votes(self) -> dict[str, bytes]:
        """The stored votes by name; each has a receipt."""
        receipts = [r for r in self.files.receipts("sejm") if "_member_votes_" in r["entity"]]
        return {r["entity"]: self.files.read(r["object"]["key"]) for r in receipts}

    def parts(self) -> str:
        """The state file."""
        return json.dumps(json.loads(self.files.read(STATE, BUCKETS[1]))["parts"])


@contextlib.contextmanager
def server(votes: dict[tuple[int, int], int], **more: Any) -> Any:
    """The store and the server."""
    with Files() as files, Settings(RULES).around():
        yield Runs(files, parliament(votes=votes, **more))


def sitting() -> str:
    """A sitting with 60 votes, stored as sent."""
    with server({(10, 58): 60}) as runs:
        stored = runs.run().votes()
        wanted = {
            f"term10_member_votes_58_{n}": runs.pages[f"{BASE}/sejm/term10/votings/58/{n}"][0].body
            for n in range(1, 61)
        }
        if runs.code != "0" or stored != wanted:
            return f"{len(stored)} files, {runs.code} {runs.said[-300:]}"
        again = runs.run()
        if again.asked or again.lists > 25:
            return f"second run: {len(again.asked)} votes asked for, {again.lists} listings"
    return f"{len(stored)} files with receipt"


def order() -> str:
    """The order in which the votes are asked for."""
    with server({(9, 80): 1, (10, 2): 2, (10, 11): 2}) as runs:
        asked = runs.run().asked
    return " ".join(f"{term}/{number}/{n}" for term, number, n in asked)


def long_load() -> tuple[str, str]:
    """100 sittings with 100 votes; what the first run and the second did."""
    with server({(10, number): 100 for number in range(1, 101)}) as runs:
        runs.run()
        said = re.search(r"sejm: (\d+ of [\d,]+) parts stored", runs.said)
        first = f'"{said.group(1)}"' if said and runs.parts() == '{"stored": 800, "of": 10000}' else runs.said[-300:]
        if len(runs.asked) != 800 or runs.asked[0] != (10, 100, 1) or runs.asked[-1] != (10, 93, 100):
            first = f"{len(runs.asked)} asked, {runs.asked[:1]} to {runs.asked[-1:]}"
        runs.run()
        begin = runs.asked[0] if runs.asked else "nothing"
        return first, f"{begin}, {runs.parts()}"


def on_list() -> str:
    """A vote on a list, without votes for or against."""
    with server({(10, 1): 1}, lists={(10, 1, 1)}) as runs:
        stored = runs.run().votes()
    entry = json.loads(stored.get("term10_member_votes_1_1", b"{}"))
    wanted = voting(10, 1, 1, ["VOTE_VALID", "ABSENT"])
    return "stored" if entry == wanted and entry["yes"] == entry["no"] == 0 else f"{entry}"


def one_fails() -> str:
    """Vote 2 of 3 is not there in the first run."""
    with server({(10, 5): 3}) as runs:
        address = f"{BASE}/sejm/term10/votings/5/2"
        good = runs.pages[address]
        runs.pages[address] = [answer(404)]
        runs.run()
        first = "failed" if runs.code != "0" and "term10_member_votes_5_2" not in runs.votes() else "good"
        before = {(10, 5, int(name.rsplit("_", 1)[1])) for name in runs.votes()}
        runs.pages[address] = good
        runs.run()
        return f"{first}, then {len(before & set(runs.asked))} asked again, {len(runs.votes())} stored"
