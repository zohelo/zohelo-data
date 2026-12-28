"""Scenario check of PUBL-043: the set of published files before can be put back.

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
from ops.proof.worlds.published_set_back import once, refused, times, twice

PROVES = ["warehouse/publish_parts/set.py", "warehouse/publish_parts/set_back.py"]


def main() -> int:
    """All scenarios of PUBL-043."""
    cases = Cases()
    one = "S-PUBL-043-1"
    two = "S-PUBL-043-2"
    done = "0, set 40 of a, before 40 of b, says what comes next"
    for words, program in (("the step", "warehouse.publish_parts.set_back"),):
        cases.same(one, words, found=lambda program=program: with_time(once(program)), expected=done)
    stamps = "made 2026-12-27T06:00:00Z, put back 2027-01-03T07:00:00Z, before made 2027-01-03T06:00:00Z"
    cases.same(one, "the times", found=lambda: with_time(times), expected=stamps)
    cases.same(two, "again", found=lambda: with_time(twice), expected="0 0, set 40 of b, before 40 of a")
    _lost, _short = refused(take="kpi/k7.json"), refused(cut="kpi/k7.json")
    return cases.end()


if __name__ == "__main__":
    raise SystemExit(main())
