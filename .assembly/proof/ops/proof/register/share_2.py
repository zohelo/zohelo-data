"""Scenario check of SRC-023: the share of every source that is in Gold.

Written by the architect before the code. The names stand in .assembly/agreed/ingestion/common/share_in_gold.py,
with the rule for what counts as loaded and as being in Gold. What it relies on:

    ingestion/common/steps.yaml   sources.share_in_gold: {run: "ingestion.common.share_in_gold:main", when: weekly}
    ops/source_status.py          the table has the column "in Gold" between "stage" and "evidence". With --runs it is
                                  the text of the kept list; "" without --runs, without the list and for a source that
                                  is not on it
"""

from __future__ import annotations

import importlib
from typing import Any

from ops.proof.cases import Cases
from ops.proof.store import Store

PROVES = ["ingestion/common/share_in_gold.py", "ingestion/common/steps.yaml", "ops/source_status.py"]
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


def main() -> int:
    """All scenarios of SRC-023."""
    cases = Cases()
    dict.fromkeys(ALL[90:], TEXT)
    three = "S-SRC-023-3"
    {**dict.fromkeys(ALL[90:92], TEXT), **dict.fromkeys(ALL[92:97], "secret")}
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
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
