"""Scenario check of EXPL-017: private now, open later by one setting.

Written by the architect before the code. The names of warehouse/explorer/audience.py are agreed in
.assembly/agreed/warehouse/explorer/audience.py. What the coder also has to know:

    warehouse/explorer/audience.yaml   "audience: owner", with a comment line that says what "everyone" would do and
                      that only the owner adds approved_by_owner
    everyone()        Reads the file below root, the repository when it is None. "owner": False. "everyone" with a day
                      in approved_by_owner: True. "everyone" without it, another word or no file: ValueError, so that a
                      build never opens the explorer by mistake.
    check_pull_request()   An empty list, or the one text of the agreed file for "everyone" without a day; for another
                      word "warehouse/explorer/audience.yaml: audience is owner or everyone". A folder without the
                      file: an empty list.
    measures_file.py  measures() leaves out every line that is not public when audience.everyone() is True, so that the
                      files of the blocks, which are made from measures(), leave them out too. It asks through the
                      module: from warehouse.explorer import audience. The argument everyone of main() and content()
                      stays.
The setting changes no sign-in: the door of the portal (portal/app/functions/_middleware.js) refuses everybody without
an account until the owner opens it. portal/worker/proof/explorer/audience.mjs proves that part.
"""

from __future__ import annotations

import contextlib
from datetime import date
import importlib
import io
import json
from pathlib import Path
import tempfile
from typing import Any
from unittest import mock

import yaml

from ops.proof.cases import Cases
from ops.proof.explorer_gold import BIRTHS, KPI, PRICE, RATE, gold, rules
from ops.proof.small_files import bucket
from ops.proof.tables import tables

PROVES = [
    "warehouse/explorer/audience.py",
    "warehouse/explorer/audience.yaml",
    "warehouse/explorer/measures_file.py",
]
ROOT = Path(__file__).resolve().parents[3]
SETTING = "warehouse/explorer/audience.yaml"
YES = date(2027, 2, 1)


def ask(function: str, said: dict[str, Any] | None) -> Any:
    """What audience.py answers for a folder with this setting."""
    module = importlib.import_module("warehouse.explorer.audience")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / SETTING
        file.parent.mkdir(parents=True)
        if said is not None:
            file.write_text(yaml.safe_dump(said), encoding="utf-8")
        try:
            return getattr(module, function)(Path(folder))
        except ValueError:
            return "error"


def files(opened: bool) -> dict[str, bytes]:
    """All files that the explorer reads, made with this setting."""
    out = io.StringIO()
    with (
        bucket() as stored,
        tables(gold()),
        rules(),
        mock.patch("warehouse.explorer.audience.everyone", return_value=opened),
        contextlib.redirect_stdout(out),
    ):
        for name in ("measures_file", "blocks_file"):
            if importlib.import_module(f"warehouse.explorer.{name}").main():
                raise RuntimeError(out.getvalue())
        return {name: body for name, body in stored.items() if name.startswith("06_published/")}


def main() -> int:
    """The part of EXPL-017 that Python proves."""
    cases = Cases()
    one, two, three = (f"S-EXPL-017-{n}" for n in range(1, 4))
    cases.same(
        one,
        "the setting today is the owner",
        found=lambda: (importlib.import_module("warehouse.explorer.audience").everyone(), (ROOT / SETTING).is_file()),
        expected=(False, True),
    )

    def marked() -> str:
        made = files(opened=True)
        lines = json.loads(made["06_published/portal/v1/measures.json"])["measures"]
        if {line["id"] for line in lines} != {KPI, BIRTHS, RATE}:
            return f"{[line['id'] for line in lines]}"
        return f"{sum(PRICE.encode() in body or PRICE in name for name, body in made.items())} in the files"

    cases.same(two, "marked measures", found=marked, expected="0 in the files")
    cases.same(
        two,
        "for the owner they are there",
        found=lambda: sum(PRICE.encode() in body for body in files(opened=False).values()),
        expected=2,
    )

    def without_yes() -> str:
        found = ask("check_pull_request", {"audience": "everyone"})
        text = f"{SETTING}: everyone needs approved_by_owner, the day on which the owner said yes"
        return "refused" if found == [text] else f"{found}"

    cases.same(three, "everyone, no yes", found=without_yes, expected="refused")
    cases.same(
        three,
        "the other settings",
        found=lambda: [
            ask("check_pull_request", said)
            for said in (
                {"audience": "owner"},
                {"audience": "everyone", "approved_by_owner": YES},
                {"audience": "all"},
                None,
            )
        ],
        expected=[[], [], [f"{SETTING}: audience is owner or everyone"], []],
    )
    cases.same(
        three,
        "what a build does with them",
        found=lambda: [
            ask("everyone", said)
            for said in (
                {"audience": "owner"},
                {"audience": "everyone", "approved_by_owner": YES},
                {"audience": "everyone"},
                {"audience": "all"},
                None,
            )
        ],
        expected=[False, True, "error", "error", "error"],
    )
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
