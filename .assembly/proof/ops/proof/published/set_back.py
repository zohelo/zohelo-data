"""Scenario check of PUBL-019: the set of published files before can be put back.

Written by the architect before the code; the names are those of .assembly/agreed/warehouse/publish_parts/set_back.py.
Settled here:

- set-before.json is the content of set.json, byte for byte, written just before the new set.json. The first run of all
  writes none. It is no file of the set: it is never named in a list and never removed.
- A file that set-before.json names stays, also when it left the list more than 24 hours ago.
- set.schema.json allows "put_back", written like "made", and still asks for the four fields of PUBL-003.
- ops/set_back.py only starts main() of warehouse/publish_parts/set_back.py and gives its answer.
"""

from __future__ import annotations

from ops.proof.cases import Cases
from ops.proof.published.set import with_time
from ops.proof.worlds.published_set_back import copied, first_run, refused

PROVES = ["warehouse/publish_parts/set.py"]


def main() -> int:
    """All scenarios of PUBL-019."""
    cases = Cases()
    five = "S-PUBL-019-5"
    _lost, _short = refused(take="kpi/k7.json"), refused(cut="kpi/k7.json")
    cases.same(five, "the first run of all", found=lambda: with_time(first_run), expected="0, set.json")
    cases.same(five, "the copy", found=lambda: with_time(copied), expected="the same, 3 files named")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
