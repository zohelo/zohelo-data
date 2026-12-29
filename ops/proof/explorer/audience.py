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

import importlib

from ops.proof.cases import Cases
from ops.proof.worlds.explorer_audience import ROOT, SETTING, YES, ask

PROVES = ["warehouse/explorer/audience.py", "warehouse/explorer/audience.yaml", "warehouse/explorer/measures_file.py"]


def main() -> int:
    """The part of EXPL-017 that Python proves."""
    cases = Cases()
    one = "S-EXPL-017-1"
    three = "S-EXPL-017-3"
    cases.same(
        one,
        "the setting today is the owner",
        found=lambda: (importlib.import_module("warehouse.explorer.audience").everyone(), (ROOT / SETTING).is_file()),
        expected=(False, True),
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
