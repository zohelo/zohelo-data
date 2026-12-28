"""Scenario check of PUBL-044: the set of published files before can be put back.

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
from ops.proof.worlds.published_set_back import kept, refused

PROVES = ["warehouse/publish_parts/set.py", "warehouse/publish_parts/set_back.py"]


def main() -> int:
    """All scenarios of PUBL-044."""
    cases = Cases()
    three = "S-PUBL-044-3"
    four = "S-PUBL-044-4"
    five = "S-PUBL-044-5"
    late = "1, the set before is older than 24 hours, nothing changed"
    cases.same(three, "25 hours", found=lambda: with_time(refused(25)), expected=late)
    gone = "1, missing: file 1, nothing changed"
    lost, short = refused(take="kpi/k7.json"), refused(cut="kpi/k7.json")
    cases.same(four, "39 of 40 files there", found=lambda: with_time(lost), expected=gone)
    cases.same(four, "a file has another size", found=lambda: with_time(short), expected=gone)
    none = "1, there is no set before, nothing changed"
    cases.same(five, "the step after the first run", found=lambda: with_time(refused(runs=1)), expected=none)
    stay = "B all there, after a new run A all there, B removed"
    cases.same(five, "which files stay", found=lambda: with_time(kept), expected=stay)
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
