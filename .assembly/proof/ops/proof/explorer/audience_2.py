"""Scenario check of EXPL-059: private now, open later by one setting.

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

import json

from ops.proof.cases import Cases
from ops.proof.explorer_gold import BIRTHS, KPI, PRICE, RATE
from ops.proof.worlds.explorer_audience import files

PROVES = ["warehouse/explorer/audience.py", "warehouse/explorer/audience.yaml", "warehouse/explorer/measures_file.py"]


def main() -> int:
    """The part of EXPL-017 that Python proves."""
    cases = Cases()
    two = "S-EXPL-059-2"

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

    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
