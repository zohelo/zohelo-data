"""Scenario check of SRC-005: the share of every source that is in Gold.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/share_in_gold.py,
with the rule for what counts as loaded and as being in Gold. What it relies on:

    ingestion/common/steps.yaml   sources.share_in_gold: {run: "ingestion.common.share_in_gold:main", when: weekly}
    ops/source_status.py          the table has the column "in Gold" between "stage" and "evidence". With --runs it is
                                  the text of the kept list; "" without --runs, without the list and for a source that
                                  is not on it
"""

from __future__ import annotations

import contextlib
import importlib
import io
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.memory import Memory
from ops.proof.store import ROOT, Store

PROVES = ["ingestion/common/share_in_gold.py", "ingestion/common/steps.yaml", "ops/source_status.py"]
FILE = "_control/share_in_gold.json"
ALL = [f"s{number:03}" for number in range(1, 101)]
TEXT = "text, not a number"


def program() -> Any:
    """The program under proof."""
    return importlib.import_module("ingestion.common.share_in_gold")


def share(in_gold: list[str], left_out: dict[str, str], loaded: list[str] | None = None) -> dict[str, Any]:
    """The share of one source with 100 loaded series."""
    return dict(program().share("nbp", ALL if loaded is None else loaded, in_gold, left_out))


def numbers(found: dict[str, Any]) -> tuple[Any, ...]:
    """Everything but the text."""
    return tuple(found[name] for name in ("loaded", "in_gold", "left_out", "without_reason", "percent", "complete"))


def counted(store: Store) -> list[str]:
    """What the program says about sources of both kinds while their tables appear."""
    one, two = "irena_stat", "bis"

    def said() -> str:
        found = {item["source"]: item for item in program().all_shares()}
        return "; ".join(f"{found[name]['text']} {found[name]['without_reason']}" for name in (one, two))

    steps = [said()]
    store.put("silver.irena_stat_electricity", [{"value": 1.0}])
    store.put("silver.bis_observations", [{"value": 1.0}])
    steps.append(said())
    store.put("gold_stage.build_irena_stat", [{"value": 1.0}])
    steps.append(said())
    return steps


def kept() -> tuple[Any, str]:
    """The list that main() keeps, and what it prints."""
    shares = [share(ALL[:90], {}), {**share([], {}, []), "source": "gleif"}]
    printed = io.StringIO()
    with (
        Memory() as memory,
        mock.patch.object(program(), "all_shares", lambda: shares),
        contextlib.redirect_stdout(printed),
    ):
        code = program().main()
        return code, memory.json(FILE) == shares, printed.getvalue().splitlines()


def status(*arguments: str, files: dict[str, Any]) -> str:
    """The cells of the source irena_stat in the table of the stages, between its name and the evidence."""
    from ops import source_status

    printed = io.StringIO()
    with (
        Memory(files),
        mock.patch.object(source_status, "last_runs", lambda *_: {}),
        contextlib.redirect_stdout(printed),
    ):
        source_status.main(list(arguments))
    table = [[cell.strip() for cell in line.split("|")[1:-1]] for line in printed.getvalue().splitlines()]
    row = next(cells for cells in table if len(cells) > 1 and cells[1] == "irena_stat")
    return f"{table[0][2:4]} {row[3]}"


def main() -> int:
    """All scenarios of SRC-005."""
    cases = Cases()
    reasons = dict.fromkeys(ALL[90:], TEXT)
    one, two, three = "S-SRC-005-1", "S-SRC-005-2", "S-SRC-005-3"
    complete = "100 percent, left out: 10 (text, not a number)"
    cases.same(one, "100, 90, 10", found=lambda: share(ALL[:90], reasons)["text"], expected=complete)
    cases.same(
        one,
        "its numbers",
        found=lambda: numbers(share(ALL[:90], reasons)),
        expected=(100, 90, {TEXT: 10}, [], 100, True),
    )
    cases.same(one, "all in Gold", found=lambda: share(ALL, {})["text"], expected="100 percent")
    cases.same(
        one,
        "a reason for a series that is in Gold, and one that is not loaded any more",
        found=lambda: numbers(share([*ALL, "old"], {"s001": TEXT, "older": TEXT})),
        expected=(100, 100, {}, [], 100, True),
    )
    cases.same(
        one,
        "all left out",
        found=lambda: numbers(share([], dict.fromkeys(ALL, TEXT))),
        expected=(100, 0, {TEXT: 100}, [], 100, True),
    )
    cases.same(two, "100, 90, 0", found=lambda: share(ALL[:90], {})["text"], expected="90 percent, 10 without a reason")
    cases.same(
        two,
        "the 10 by name",
        found=lambda: numbers(share(ALL[:90], {})),
        expected=(100, 90, {}, ALL[90:], 90, False),
    )
    some = {**dict.fromkeys(ALL[90:92], TEXT), **dict.fromkeys(ALL[92:97], "secret")}
    cases.same(
        two,
        "two reasons and 3 without one",
        found=lambda: share(ALL[:90], some)["text"],
        expected="96 percent, left out: 5 (secret), 2 (text, not a number), 3 without a reason",
    )
    cases.same(
        two,
        "one of 1,000 is missing: not rounded up to 100",
        found=lambda: share([str(n) for n in range(999)], {}, [str(n) for n in range(1000)])["text"],
        expected="99 percent, 1 without a reason",
    )
    cases.same(three, "0 loaded", found=lambda: share([], {}, [])["text"], expected="nothing loaded")
    cases.same(three, "its numbers", found=lambda: numbers(share([], {}, [])), expected=(0, 0, {}, [], None, False))
    with Store() as store:
        cases.same(
            three,
            "read from the store: no table, clean tables, a Gold table of the first",
            found=lambda: counted(store),
            expected=[
                "nothing loaded []; nothing loaded []",
                "0 percent, 1 without a reason ['irena_stat_electricity']; "
                "0 percent, 1 without a reason ['bis_observations']",
                "100 percent []; 0 percent, 1 without a reason ['bis_observations']",
            ],
        )
    lines = ["nbp: 90 percent, 10 without a reason", "gleif: nothing loaded"]
    cases.same(two, "the list is kept and printed", found=kept, expected=(0, True, lines))
    files = {FILE: [{"source": "irena_stat", "text": complete}]}
    head = "['stage', 'in Gold']"
    cases.same(one, "in the table", found=lambda: status("--runs", files=files), expected=f"{head} {complete}")
    cases.same(one, "a table without the list", found=lambda: status("--runs", files={}), expected=f"{head} ")
    cases.same(one, "a table without --runs", found=lambda: status(files=files), expected=f"{head} ")
    cases.same(
        one,
        "the step",
        found=lambda: yaml.safe_load((ROOT / "ingestion/common/steps.yaml").read_text())["sources.share_in_gold"],
        expected={"run": "ingestion.common.share_in_gold:main", "when": "weekly"},
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
